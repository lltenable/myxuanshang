"""GPU 版 PP-OCR 全量回放：测识别率与耗时。"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

import bounty
import ocr_gpu
from vision import Frame
import tracker_reader as reader
from build_tracker_templates import TRACK, pieces_of

VOCAB = sorted(set(bounty.MONSTER_SCENE) | {'冰凝结晶', '野猪牙', '野猪肉'}, key=len, reverse=True)


def pick(text: str):
    clean = re.sub(r'[^\u4e00-\u9fa5]', '', text or '')
    hits = [n for n in VOCAB if n in clean]
    return max(hits, key=len) if hits else None


def main() -> int:
    print('providers:', ocr_gpu.providers(), flush=True)
    eng_ok = ocr_gpu.available()
    frames = []
    for p in sorted(Path('runs').rglob('*.png')):
        try:
            with Image.open(p) as im:
                if im.size == (1600, 900):
                    frames.append(p)
        except Exception:
            continue
    print(f'存档帧 {len(frames)}', flush=True)

    total = ok = 0
    t_all = time.time()
    fails = []
    for i, path in enumerate(frames, 1):
        if i % 100 == 0:
            print(f'  {i}/{len(frames)}  {time.time()-t_all:.0f}s', flush=True)
        try:
            frame = Frame(path)
        except Exception:
            continue
        rows = [r for r in reader._rows(frame) if r['red']]
        if not rows:
            continue
        words = ocr_gpu.read_words(Image.fromarray(frame.rgb))
        for row in rows:
            if row.get('yellow'):
                continue
            ps = pieces_of(frame, row)
            if not ps or max(p.shape[0] for p in ps) < 14 or max(p.shape[0] for p in ps) > 24:
                continue
            total += 1
            text = ''.join(w[0] for w in words if abs(w[2] - row['y0']) <= 12)
            name = pick(text)
            if name:
                ok += 1
            elif len(fails) < 15:
                fails.append((Path(path).name, row['y0'], text))
    rate = 100.0 * ok / max(1, total)
    print(f'目标行 {total}，PP-OCR(GPU) 认出 {ok}，识别率 {rate:.2f}%')
    print(f'总耗时 {time.time()-t_all:.0f}s')
    for f in fails:
        print('  ✗', f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
