import json
import numpy as np, cv2
from PIL import Image
import tracker_reader as tr
from vision import Frame
from build_tracker_templates import pieces_of, OUT
ids={}
for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8')):
    with Image.open(OUT/f"{m['name']}.png") as im: ids[m['name']]=np.asarray(im.convert('L'))
f = Frame('runs/liveverify/20261207-220841-998145/0001-start.png')
for row in tr._rows(f):
    if not row['red']: continue
    for piece in pieces_of(f, row):
        h,w=piece.shape
        scores=[]
        for tid,tpl in ids.items():
            if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
            s=cv2.resize(piece.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
            r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
            scores.append((round(r,3),tid,tpl.shape))
        scores.sort(reverse=True)
        print('y',row['y0'],'piece',piece.shape,'top', scores[:3], 'cands', len(scores))
