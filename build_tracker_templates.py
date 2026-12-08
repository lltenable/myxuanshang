"""从实机跟踪帧里精确裁剪任务栏怪物名模板。

裁剪原则（用户要求）：只要红字本身，四周多余像素一律不要。
    1. 在红字掩码上按列投影切出「一条词组」；
    2. 再用红字像素的包围盒把上下左右收紧；
    3. 同尺寸模板互相匹配归并，得到每个怪物名唯一的一张裁片。

产物：
    templates/tracker/<name>.png   运行期匹配用的模板（红字掩码，-template 读取口径）
    runs/tracker-harvest/manifest.json  裁片清单（尺寸、命中帧数、例帧、行 y）
    runs/tracker-harvest-contact.png    放大 4 倍的对照图，供人工核对命名
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import bounty
import tracker_reader as reader
from vision import Frame

ROOT = Path(__file__).resolve().parent
TPL = ROOT / "templates" / "tracker"
OUT = ROOT / "runs" / "tracker-harvest"
TRACK = reader.TRACK

MIN_W, MAX_W = 30, 92      # 两字名约 34~36px、三字约 50px、四字约 67px；超 92 只可能是两段拼在一起
MIN_H, MAX_H = 14, 20      # 红字行高实测 15~17px


def frames() -> list[Path]:
    found = sorted((ROOT / "runs").rglob("*tracker.png"))
    found += sorted((ROOT / "probe").glob("*.png"))
    return found


def red_mask(frame: Frame, band) -> np.ndarray:
    """红字掩码。实测红字是纯红（G=B=0），边缘抗锯齿落在 r≈70~150，
    阈值卡在 150 会把字缘削掉、把四字名切成两片，所以放宽到 r>70 且红通道明显高于 G/B。"""
    rgb = frame.crop(band).astype(np.int16)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((r > 70) & ((r - g) > 40) & ((r - b) > 40)).astype(np.uint8) * 255


def word_runs(mask: np.ndarray, max_gap: int = 7) -> list[tuple[int, int]]:
    cols = (mask.sum(axis=0) > 0).astype(np.uint8)
    out, start, gap = [], None, 0
    for x, on in enumerate(cols):
        if on:
            if start is None:
                start = x
            gap = 0
        elif start is not None:
            gap += 1
            if gap > max_gap:
                if x - gap - start >= MIN_W:
                    out.append((start, x - gap))
                start, gap = None, 0
    if start is not None and len(cols) - start >= MIN_W:
        out.append((start, len(cols) - 1))
    return out


def pieces_of(frame: Frame, row: dict) -> list[np.ndarray]:
    """一行红字 → 若干独立裁片（按字组切，再各自收紧）。建库与回放必须共用这一套切法。

    只保留真正的文字切片：字高小于 12px 的都是被战斗提示压住、被进度条截断的
    红字残片，它们不是目标行内容，留在分母里会污染识别率。
    """
    band = (TRACK[0], max(0, row["y0"] - 2), TRACK[2], row["y1"] + 2)
    mask = red_mask(frame, band)
    out = []
    for x0, x1 in word_runs(mask):
        piece = tight(mask[:, x0:x1 + 1])
        if piece is None:
            continue
        h, w = piece.shape
        if h < 12 or w < 30:
            continue
        out.append(piece)
    return out


def tight(mask: np.ndarray) -> np.ndarray | None:
    """按红字像素包围盒收紧，上下左右不留空白。"""
    rows = np.where(mask.sum(axis=1) > 0)[0]
    cols = np.where(mask.sum(axis=0) > 0)[0]
    if not len(rows) or not len(cols):
        return None
    return mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def same_size_match(a: np.ndarray, a_w: int, a_h: int, g: dict) -> float:
    """判断两个裁片是不是同一个名字。

    同一个名字在不同帧里宽度会差 1~3px（抗锯齿、缩放），高度一致。
    所以先按高度筛（±3px），再把两边都归一化到同一尺寸比形状相关度。
    """
    if abs(a_h - g["h"]) > 3:
        return 0.0
    if abs(a_w - g["w"]) > 6:
        return 0.0
    scaled = cv2.resize(a.astype(np.float32), (g["w"], g["h"]), interpolation=cv2.INTER_AREA)
    return float(cv2.matchTemplate(scaled, g["mask"].astype(np.float32), cv2.TM_CCOEFF_NORMED).max())


def harvest() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    groups: list[dict] = []
    seen_frames = 0
    for path in frames():
        try:
            frame = Frame(path)
        except Exception:
            continue
        seen_frames += 1
        for row in reader._rows(frame):
            if not row["red"]:
                continue
            for piece in pieces_of(frame, row):
                h, w = piece.shape
                if not (MIN_W <= w <= MAX_W and MIN_H <= h <= MAX_H):
                    continue
                for g in groups:
                    if same_size_match(piece, w, h, g) > 0.90:
                        g["count"] += 1
                        g["frames"].append(str(path))
                        break
                else:
                    groups.append(dict(w=w, h=h, count=1, mask=piece, frames=[str(path)], y=row["y0"]))
    groups.sort(key=lambda g: -g["count"])

    known = {}
    for png in sorted(TPL.glob("*.png")):
        if png.name.startswith("auto-"):
            continue
        with Image.open(png) as im:
            known[png.stem] = np.asarray(im.convert("L"))

    manifest = []
    for i, g in enumerate(groups):
        name = f"auto-{i:02d}"
        ident, score = None, 0.0
        for nm, tpl in known.items():
            if abs(tpl.shape[1] - g["w"]) > 3 or abs(tpl.shape[0] - g["h"]) > 2:
                continue
            r = float(cv2.matchTemplate(cv2.resize(g["mask"].astype(np.float32), (tpl.shape[1], tpl.shape[0]),
                                                   interpolation=cv2.INTER_NEAREST).astype(np.float32),
                                         tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
            if r > score:
                ident, score = nm, r
        label = ident if score >= 0.92 else name
        Image.fromarray(g["mask"]).save(OUT / f"{name}.png")
        if score >= 0.92:
            Image.fromarray(g["mask"]).save(TPL / f"{label}.png")
        manifest.append(dict(name=name, label=label, matched=ident, score=round(score, 3),
                             w=g["w"], h=g["h"], count=g["count"], frame=g["frames"][0], y=g["y"]))
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    contact(manifest)
    return dict(frames=seen_frames, candidates=len(groups), auto=sum(1 for m in manifest if m["label"].startswith("auto")),
                known=sum(1 for m in manifest if not m["label"].startswith("auto")), items=manifest)


def contact(manifest) -> None:
    """放大 4 倍的黑底白字对照图，只含裁片本身，供人工核对。"""
    scale = 4
    tiles = []
    for m in manifest:
        if m["count"] < 2:
            continue
        with Image.open(OUT / f"{m['name']}.png") as im:
            a = np.asarray(im.convert("L"))
        img = Image.fromarray(255 - a).resize((a.shape[1] * scale, a.shape[0] * scale), Image.NEAREST)
        tile = Image.new("L", (img.width + 320, img.height + 16), 0)
        tile.paste(img, (300, 8))
        d = ImageDraw.Draw(tile)
        d.text((6, 10), f"{m['name']} {m['w']}x{m['h']} n={m['count']} {m['label']}", fill=200)
        tiles.append(tile)
    if not tiles:
        return
    width = max(t.width for t in tiles)
    height = sum(t.height for t in tiles)
    sheet = Image.new("L", (width, height), 0)
    y = 0
    for t in tiles:
        sheet.paste(t, (0, y))
        y += t.height
    sheet.save(OUT / "contact.png")


def main() -> int:
    parser = argparse.ArgumentParser(description="精确裁剪任务栏怪物名模板")
    parser.parse_args()
    stats = harvest()
    print(json.dumps({k: v for k, v in stats.items() if k != "items"}, ensure_ascii=False))
    for m in stats["items"]:
        print(f"{m['name']:8s} {m['w']:>3}x{m['h']:<3} n={m['count']:<3} label={m['label']:<8s} match={m['matched']}:{m['score']}  {Path(m['frame']).name} y={m['y']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
