import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import pieces_of, OUT

targets = ['auto-12','auto-16','auto-17','auto-21','auto-24','auto-25','auto-26','auto-27','auto-28','auto-29','auto-30','auto-31','auto-32']
man = {m['name']: m for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))}
# 找到每个未定名裁片出现的帧，打印该行 OCR（放大 6 倍）与该块任务名
seen = {t: 0 for t in targets}
for path in sorted(Path('runs').rglob('*tracker.png')):
    try: f = Frame(path)
    except Exception: continue
    rows = reader._rows(f); lines = ocr.read_lines(f, reader.TRACK)
    head = ''
    for row in rows:
        text = next((t for y,t in lines if abs(y-row['y0'])<=4), '')
        if row['kind']=='head':
            head = text; continue
        if not row['red']: continue
        for piece in pieces_of(f, row):
            for t in targets:
                m = man[t]
                if abs(piece.shape[1]-m['w'])<=2 and abs(piece.shape[0]-m['h'])<=2:
                    if seen[t] < 2:
                        zoom = ocr.read_lines(f, (reader.TRACK[0], max(0,row['y0']-2), reader.TRACK[2], row['y1']+2), scale=6)
                        print(f"{t} w={m['w']} head={head!r} ocr6={zoom}")
                    seen[t] += 1
print('counts', seen)
