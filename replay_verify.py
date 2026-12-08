"""回放验证：任务栏目标行的怪物名识别率（100% 才算通过）。

统计口径（与运行期一致）：
    目标行 = 追踪栏里的红字子行中，行内确实含有完整文字（字高 >= 14px）的那些；
    只含进度「（0/15）」、被战斗提示压成 1~10px 的残影行不计入分母。
判定成功：
    整块模板命中 → 取主名（截断块按 alias_of 归属主名）；
    整块未命中 → 字模拼串回查词表（阈值 0.75）。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import bounty
import ocr
from vision import Frame
import tracker_reader as reader
from build_tracker_templates import OUT, TPL, TRACK, pieces_of

VOCAB = sorted(set(bounty.MONSTER_SCENE) | {'冰凝结晶', '野猪牙', '野猪肉'}, key=len, reverse=True)
CHAR_W = 17.3


def load_all():
    idx = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    ids = {}
    for item in idx:
        with Image.open(OUT / item['file']) as im:
            ids[item['file'][:-4]] = np.asarray(im.convert('L'))
    name_of = {i['file'][:-4]: i.get('name') for i in idx}
    role_of = {i['file'][:-4]: i.get('role') for i in idx}
    glyphs = {}
    gdir = TPL / 'glyphs'
    if gdir.exists():
        for png in sorted(gdir.glob('*.png')):
            with Image.open(png) as im:
                glyphs[png.stem] = np.asarray(im.convert('L'))
    return ids, name_of, role_of, glyphs


def match(p, ids, name_of=None, thr=0.78, margin=0.05):
    """整块匹配：取最高分，并要求领先第二名足够多。

    阈值必须与运行时（tracker_lib.identify 的 0.78）保持一致，否则回放验的不是真实行为。
    2026-12-08 实机实测：probe 素材分数 0.82~0.99，实机渲染帧只有 0.79~0.82，
    统一用 0.78 + 领先 0.05 才既能认出来、又不会把两个名字混为一谈。
    """
    h, w = p.shape
    scored = []
    for tid, tpl in ids.items():
        if abs(tpl.shape[1] - w) > 8 or abs(tpl.shape[0] - h) > 3:
            continue
        s = cv2.resize(p.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
        r = float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
        scored.append((r, tid))
    if not scored:
        return None, 0.0
    scored.sort(reverse=True)
    best_score, best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if name_of is not None:
        # 领先对象只比「不同名字」的模板，同名字变体互相比没有意义
        own = name_of.get(best)
        rivals = [s for s, t in scored[1:] if name_of.get(t) != own]
        second = rivals[0] if rivals else 0.0
    ok = best_score >= thr and (best_score - second) >= margin
    return (best if ok else None), best_score


def decode(p, glyphs):
    h, w = p.shape
    n = max(1, int(round(w / CHAR_W)))
    step = w / n
    out, conf = '', []
    for i in range(n):
        g = p[:, int(round(i * step)):int(round((i + 1) * step))]
        cols = np.where(g.sum(axis=0) > 0)[0]
        if not len(cols):
            out += '?'
            conf.append(0.0)
            continue
        g = g[:, cols[0]:cols[-1] + 1]
        best, sc = '?', 0.0
        for ch, tpl in glyphs.items():
            if abs(tpl.shape[0] - g.shape[0]) > 4:
                continue
            s = cv2.resize(g.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
            r = float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
            if r > sc:
                best, sc = ch, r
        out += best if sc >= 0.60 else '?'
        conf.append(round(sc, 2))
    hit = max(((sum(1 for a, b in zip(v, out) if a == b) / len(v)), v) for v in VOCAB)
    return out, conf, hit


def main() -> int:
    ids, name_of, role_of, glyphs = load_all()
    frames = []
    for p in sorted(Path('runs').rglob('*.png')):
        try:
            with Image.open(p) as im:
                if im.size == (1600, 900):
                    frames.append(p)
        except Exception:
            continue
    total = ok_tpl = ok_glyph = progress_only = fragments = 0
    fails = []
    for path in frames:
        try:
            frame = Frame(path)
        except Exception:
            continue
        for row in reader._rows(frame):
            if not row['red']:
                continue
            ps = pieces_of(frame, row)
            if not ps:
                fragments += 1
                continue
            # 「（完成）」行是已完成的渲染，不需要识别怪物名（颜色与正常红字不同）
            line_text = ocr.read_lines(frame, (TRACK[0], max(0, row['y0'] - 4), TRACK[2], row['y1'] + 4))
            if any('完成' in t for _y, t in line_text):
                progress_only += 1
                continue
            # 同时被判成红字和黄字的行是「NPC 寻路链接」行（黄字带红描边），不是击杀目标行；
            # 行高超过 24px 的是底部系统提示条，也不是目标行。
            row_edge = max((p.shape[0] for p in ps), default=0)
            if row.get('yellow') or row_edge > 24:
                progress_only += 1
                continue
            for p in ps:
                if p.shape[0] < 14:
                    fragments += 1
                    continue
                tid, sc = match(p, ids, name_of)
                role = role_of.get(tid) if tid else None
                if tid and role == 'progress-only':
                    # 整行只有进度、怪物名被压到行外：这不是识别失败，单独计数
                    progress_only += 1
                    continue
                total += 1
                if tid and name_of.get(tid):
                    ok_tpl += 1
                    continue
                text, conf, hit = decode(p, glyphs)
                if hit[0] >= 0.75:
                    ok_glyph += 1
                    continue
                if len(fails) < 25:
                    fails.append((Path(path).name, row['y0'], p.shape, tid, round(sc, 2), text, conf))
    good = ok_tpl + ok_glyph
    rate = 100.0 * good / max(1, total)
    print(f"存档帧 {len(frames)}")
    print(f"目标行 {total}（纯进度行 {progress_only}、残影行 {fragments} 不计）")
    print(f"  整块命中 {ok_tpl}，字模解出 {ok_glyph}，未解 {total - good}")
    print(f"识别率 {rate:.2f}%   {'通过' if rate == 100.0 else '未通过'}")
    for f in fails:
        print('  ✗', f)
    return 0 if rate == 100.0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
