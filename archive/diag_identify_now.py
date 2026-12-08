import json, time
from pathlib import Path
import numpy as np, cv2
from PIL import Image
import bounty, tracker_reader as reader
from build_tracker_templates import pieces_of

OUT = Path('runs/tracker-harvest')
idx = json.loads((Path('templates/tracker/index.json')).read_text(encoding='utf-8'))
ids = {}
for item in idx:
    p = OUT / item['file']
    if p.exists():
        with Image.open(p) as im: ids[item['file'][:-4]] = (np.asarray(im.convert('L')), item.get('name'))
print('库内模板:', len(ids), '已命名:', sum(1 for v in ids.values() if v[1]))

def match(piece):
    h, w = piece.shape
    best, score = None, 0.0
    for tid, (tpl, name) in ids.items():
        if abs(tpl.shape[1] - w) > 8 or abs(tpl.shape[0] - h) > 3: continue
        s = cv2.resize(piece.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
        r = float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
        if r > score: best, score = name, r
    return best, round(score, 3)

d = bounty.Device(4)
for i in range(30):
    f = d.screen()
    if not bounty.in_battle(f) and bounty.tracker_rows(f): break
    time.sleep(2)
print('--- 当前帧红字行识别 ---')
for row in reader._rows(f):
    if not row['red']: continue
    for p in pieces_of(f, row):
        n, s = match(p)
        print(f"  y={row['y0']:3d} {p.shape} -> {n} ({s})")
