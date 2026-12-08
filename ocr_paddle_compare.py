"""PP-OCR（RapidOCR / onnxruntime）与现有图匹配方案的任务栏识别对比。

对同一批存档帧，统计两套方案在「红字目标行的怪物名」上的识别率。
PP-OCR 侧：对追踪栏区域整块识别，按行归属到红字行，再从文本里取怪物名。
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

import bounty
import tracker_reader as reader
from vision import Frame

VOCAB = sorted(set(bounty.MONSTER_SCENE) | {'冰凝结晶', '野猪牙', '野猪肉'}, key=len, reverse=True)
ALIAS = {}
for name in VOCAB:
    ALIAS[name] = name


def pick_monster(text: str) -> str | None:
    clean = re.sub(r'[^\u4e00-\u9fa5]', '', text or '')
    hits = [n for n in VOCAB if n in clean]
    if not hits:
        return None
    return max(hits, key=len)


def main() -> int:
    engine = RapidOCR()
    frames = []
    for p in sorted(Path('runs').rglob('*.png')):
        try:
            with Image.open(p) as im:
                if im.size == (1600, 900):
                    frames.append(p)
        except Exception:
            continue
    print(f"存档帧 {len(frames)}", flush=True)

    total = ocr_ok = 0
    fails = []
    t0 = time.time()
    for i, path in enumerate(frames, 1):
        if i % 50 == 0:
            print(f"  {i}/{len(frames)}  已用 {time.time()-t0:.0f}s", flush=True)
        try:
            frame = Frame(path)
        except Exception:
            continue
        rows = [r for r in reader._rows(frame) if r['red']]
        if not rows:
            continue
        # 整帧送检：实测比只喂追踪栏准得多（追踪栏边缘的字会被检测器裁掉，
        # 整帧有上下文，「·九里弹蜂(10/15)」置信度从 0.78 升到 0.855）。
        res, _ = engine(np.asarray(Image.fromarray(frame.rgb)))
        boxes = []
        for item in (res or []):
            pts = item[0]
            y = min(p[1] for p in pts)
            boxes.append((y, item[1]))
        from build_tracker_templates import pieces_of
        for row in rows:
            if row.get('yellow'):
                continue
            # 与图匹配方案同口径：只统计行内存在完整文字的目标行，
            # 被战斗提示压成残影（字高 < 14px）的行、以及只剩进度的行不计。
            ps = pieces_of(frame, row)
            if not ps or max(p.shape[0] for p in ps) < 14 or max(p.shape[0] for p in ps) > 24:
                continue
            total += 1
            text = ''
            for y, t in boxes:
                if abs(y - row['y0']) <= 10:
                    text += t
            name = pick_monster(text)
            if name:
                ocr_ok += 1
            elif len(fails) < 20:
                fails.append((Path(path).name, row['y0'], text))
    rate = 100.0 * ocr_ok / max(1, total)
    print(f"红字目标行 {total}，PP-OCR 认出 {ocr_ok}，识别率 {rate:.2f}%")
    for f in fails:
        print('  ✗', f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
