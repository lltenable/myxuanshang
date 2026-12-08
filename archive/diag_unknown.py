import json, collections
from pathlib import Path
import numpy as np
from PIL import Image
import bounty, ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import pieces_of, OUT, TRACK

ids = {}
man = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
for m in man:
    with Image.open(OUT/f"{m['name']}.png") as im:
        ids[m['name']] = np.asarray(im.convert('L'))
import cv2
def match(piece):
    best, score = None, 0.0
    h,w = piece.shape
    for tid,tpl in ids.items():
        if abs(tpl.shape[1]-w)>4 or abs(tpl.shape[0]-h)>3: continue
        s=cv2.resize(piece.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_NEAREST)
        r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
        if r>score: best,score=tid,r
    return best,score

# 统计每个未定名裁片出现时所在块的任务名
from label_tracker_templates import monsters_in_head, chars_of
unknown_sets = collections.defaultdict(set)
nohit = collections.Counter()
for path in [p for p in Path('runs').rglob('*tracker.png')]:
    try: f = Frame(path)
    except Exception: continue
    rows = reader._rows(f); lines = ocr.read_lines(f, TRACK)
    head = ''
    for row in rows:
        text = next((t for y,t in lines if abs(y-row['y0'])<=4), '')
        if row['kind']=='head':
            head = text; continue
        if not row['red']: continue
        for piece in pieces_of(f, row):
            tid, score = match(piece)
            if tid is None:
                nohit[f"{piece.shape[1]}x{piece.shape[0]}"] += 1
            elif tid in ('auto-12','auto-16','auto-17','auto-21','auto-24','auto-25','auto-26','auto-27','auto-28','auto-29','auto-30','auto-31','auto-32'):
                cands = monsters_in_head(head) or {'<空>'}
                unknown_sets[tid].add((tuple(sorted(cands)), piece.shape[1]))
print('未命中切片的宽度分布:', nohit.most_common(12))
for tid, s in sorted(unknown_sets.items()):
    print(tid, sorted(s)[:6])
