"""任务栏怪物名识别：整理行文本 + 单字模滑动匹配。

关键事实（实机实测）：
    任务栏一行红字里既有怪物名也有进度（如「苍蝇老虎（0/15）」），
    怪物名后面紧跟数字和括号，因此「按行切一个整块再和模板比」必然失败。
正确做法：
    1. 把整行红字按等宽字宽切开（CJK 等宽），去掉数字/括号/标点这些非汉字字位；
    2. 每个汉字字位与「单字模库」比对，得到字与置信度；
    3. 连续的高置信度汉字拼成候选串，再在怪物词表里找最匹配的名字。
这样不需要切出一个完整的名字块，也不依赖小字 OCR。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import bounty
import ocr
import tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, TPL, TRACK, pieces_of, red_mask, tight, word_runs

VOCAB = sorted(set(bounty.MONSTER_SCENE) | {'冰凝结晶', '野猪牙', '野猪肉'}, key=len, reverse=True)
GLYPH_DIR = TPL / 'glyphs'
GLYPH_IDX = TPL / 'glyph_index.json'


def char_widths() -> dict[int, int]:
    return {2: 35, 3: 51, 4: 68, 5: 85}


def split_row(frame: Frame, row: dict) -> list[tuple[int, int]]:
    """把一整行红字按等宽字位切开，返回 [(x0, x1)]。"""
    band = (TRACK[0], max(0, row['y0'] - 2), TRACK[2], row['y1'] + 2)
    mask = red_mask(frame, band)
    cols = np.where(mask.sum(axis=0) > 0)[0]
    if not len(cols):
        return []
    left, right = int(cols[0]), int(cols[-1])
    width = right - left + 1
    n = max(1, int(round(width / 35)))
    step = width / n
    # cols 是 band 内的相对列，换算回屏幕绝对坐标
    return [(int(round(TRACK[0] + left + i * step)), int(round(TRACK[0] + left + (i + 1) * step)))
            for i in range(n)]


def glyph_of(frame: Frame, row: dict, x0: int, x1: int) -> np.ndarray | None:
    band = (TRACK[0], max(0, row['y0'] - 2), TRACK[2], row['y1'] + 2)
    mask = red_mask(frame, band)
    # band 从 TRACK[0] 起裁，所以掩码列 = 绝对 x - TRACK[0]
    left = max(0, x0 - TRACK[0])
    right = max(left + 1, x1 - TRACK[0])
    sub = mask[:, left:right]
    if sub.size == 0:
        return None
    rows = np.where(sub.sum(axis=1) > 0)[0]
    if not len(rows) or rows[-1] - rows[0] < 12:
        return None
    return sub[rows[0]:rows[-1] + 1]


def build_glyph_bank() -> dict[str, list[np.ndarray]]:
    """从已定名的整块模板里按等宽切出单字，作为字模库。"""
    bank: dict[str, list[np.ndarray]] = {}
    index = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    for item in index:
        name = item.get('name')
        if not name:
            continue
        with Image.open(OUT / item['file']) as im:
            piece = np.asarray(im.convert('L'))
        n = len(name)
        w = piece.shape[1]
        step = w / n
        for i, ch in enumerate(name):
            x0, x1 = int(round(i * step)), int(round((i + 1) * step))
            sub = piece[:, x0:x1]
            cols = np.where(sub.sum(axis=0) > 0)[0]
            if not len(cols):
                continue
            g = sub[:, cols[0]:cols[-1] + 1]
            rows = np.where(g.sum(axis=1) > 0)[0]
            if len(rows):
                g = g[rows[0]:rows[-1] + 1]
            bank.setdefault(ch, []).append(g)
    return bank


def match_glyph(g: np.ndarray, bank: dict[str, list[np.ndarray]]) -> tuple[str, float]:
    best, score = '', 0.0
    for ch, glyphs in bank.items():
        for tpl in glyphs:
            if abs(tpl.shape[0] - g.shape[0]) > 4:
                continue
            s = cv2.resize(g.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
            r = float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
            if r > score:
                best, score = ch, r
    return best, score


def main() -> int:
    TPL.mkdir(parents=True, exist_ok=True)
    bank = build_glyph_bank()
    print(f"字库 {len(bank)} 字: {''.join(sorted(bank))}", flush=True)
    GLYPH_DIR.mkdir(exist_ok=True)
    meta = {}
    for ch, glyphs in bank.items():
        Image.fromarray(glyphs[0]).save(GLYPH_DIR / f"{ch}.png")
        meta[ch] = dict(count=len(glyphs), w=int(glyphs[0].shape[1]), h=int(glyphs[0].shape[0]))
    GLYPH_IDX.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')

    # 回放：整行按字位解，逐位输出
    frames = [p for p in sorted(Path('runs').rglob('*.png'))]
    total = read_ok = 0
    examples = []
    for path in frames:
        try:
            frame = Frame(path)
        except Exception:
            continue
        for row in reader._rows(frame):
            if not row['red']:
                continue
            slots = split_row(frame, row)
            if len(slots) < 2:
                continue
            total += 1
            chars, confs = [], []
            for x0, x1 in slots:
                g = glyph_of(frame, row, x0, x1)
                if g is None:
                    chars.append('?')
                    confs.append(0.0)
                    continue
                ch, sc = match_glyph(g, bank)
                chars.append(ch if sc >= 0.62 else '?')
                confs.append(round(sc, 2))
            text = ''.join(chars)
            hit = max(((sum(1 for a, b in zip(name, text) if a == b) / len(name)), name) for name in VOCAB)
            if hit[0] >= 0.75:
                read_ok += 1
            if len(examples) < 20:
                examples.append((Path(path).name, row['y0'], text, confs, round(hit[0], 2), hit[1]))
    print(f"整行解字：{read_ok}/{total} 行命中词表", flush=True)
    for e in examples:
        print('  ', e)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
