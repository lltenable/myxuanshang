import json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from build_tracker_templates import pieces_of, OUT
import ocr, tracker_reader as reader
from vision import Frame

man = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
def load(tid):
    with Image.open(OUT/f"{tid}.png") as im: return np.asarray(im.convert('L'))
tpl = {m['name']: load(m['name']) for m in man}
# 同一名字的不同裁片，两两相似度（按宽度归一化后比）
names = {}
for m in man:
    names.setdefault(m.get('label') or m['name'], []).append(m['name'])
for nm, tids in names.items():
    if len(tids) < 2: continue
    print(nm, [(t, tpl[t].shape) for t in tids])
    for i in range(len(tids)):
        for j in range(i+1, len(tids)):
            a, b = tpl[tids[i]], tpl[tids[j]]
            w = max(a.shape[1], b.shape[1])
            ra = cv2.resize(a.astype(np.float32), (w, 17)); rb = cv2.resize(b.astype(np.float32), (w, 17))
            print('   ', tids[i], 'vs', tids[j], round(float(cv2.matchTemplate(ra, rb, cv2.TM_CCOEFF_NORMED).max()), 3))
