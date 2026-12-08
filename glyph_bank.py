"""任务栏怪物名：整块模板库 + 按字簇切分的字模库（不依赖小字 OCR）。

两类资源都落在 templates/tracker/：
    index.json    整块模板（一个完整的怪物名，宽度含 2~4 字）
    glyphs/       单字模，用于拼名字；按红字列簇切分，不按平均分
运行期识别顺序：
    1. 整块模板匹配（最可靠，实测同类帧 0.96+）；
    2. 整块未命中时，把该行按字簇切开、逐字查字模，拼出名字再对词表。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import bounty
from build_tracker_templates import OUT, TPL, red_mask, tight

GLYPH_DIR = TPL / 'glyphs'
GLYPH_IDX = TPL / 'glyph_index.json'
VOCAB = sorted(set(bounty.MONSTER_SCENE) | {'冰凝结晶', '野猪牙', '野猪肉'}, key=len, reverse=True)


def clusters(piece: np.ndarray, max_gap: int = 1) -> list[tuple[int, int]]:
    """按列簇把整块切成单字：汉字之间至少有一个空列。"""
    cols = (piece.sum(axis=0) > 0).astype(np.uint8)
    out, start, gap = [], None, 0
    for x, on in enumerate(cols):
        if on:
            if start is None:
                start = x
            gap = 0
        elif start is not None:
            gap += 1
            if gap > max_gap:
                out.append((start, x - gap))
                start, gap = None, 0
    if start is not None:
        out.append((start, len(cols) - 1))
    return out


def main() -> int:
    index = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    GLYPH_DIR.mkdir(parents=True, exist_ok=True)
    bank = {}
    for item in index:
        name = item.get('name')
        if not name:
            continue
        with Image.open(OUT / item['file']) as im:
            piece = np.asarray(im.convert('L'))
        # CJK 等宽：实测「光舞幻蝶」的字起点是 0/18/35/53，间距 17~18px，
        # 笔画之间没有空白列，所以只能按宽度等分，不能靠列簇切。
        w = piece.shape[1]
        if abs(w / len(name) - 17.3) > 2.5:
            continue
        step = w / len(name)
        spans = [(int(round(i * step)), int(round((i + 1) * step)) - 1) for i in range(len(name))]
        for ch, (x0, x1) in zip(name, spans):
            g = piece[:, x0:x1 + 1]
            rows = np.where(g.sum(axis=1) > 0)[0]
            if len(rows):
                g = g[rows[0]:rows[-1] + 1]
            bank.setdefault(ch, []).append(g)

    meta = {}
    for ch, glyphs in bank.items():
        Image.fromarray(glyphs[0]).save(GLYPH_DIR / f"{ch}.png")
        meta[ch] = dict(w=int(glyphs[0].shape[1]), h=int(glyphs[0].shape[0]), variants=len(glyphs))
    GLYPH_IDX.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"字库 {len(bank)} 字：{''.join(sorted(bank))}", flush=True)
    print(f"字模目录 {GLYPH_DIR}", flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
