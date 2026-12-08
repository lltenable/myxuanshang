import json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
import bounty, ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, TPL, pieces_of, red_mask, tight

ids = {}
for png in sorted(OUT.glob('auto-*.png')):
    with Image.open(png) as im: ids[png.stem] = np.asarray(im.convert('L'))
names = {i['file'][:-4]: i.get('name') for i in json.loads((TPL/'index.json').read_text(encoding='utf-8'))}
unnamed = [t for t, n in names.items() if not n]
print('未命名整块:', unnamed)

def match(p):
    h,w=p.shape; best,sc=None,0.0
    for tid,tpl in ids.items():
        if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
        s=cv2.resize(p.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
        r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
        if r>sc: best,sc=tid,r
    return best,sc

# 未命名整块出现时的任务名 + 同块其它已命名目标
ctx = {}
for path in sorted(Path('runs').rglob('*.png')):
    try: f = Frame(path)
    except Exception: continue
    rows = reader._rows(f); lines = ocr.read_lines(f, reader.TRACK)
    head=''; items=[]
    for row in rows:
        t = next((x for y,x in lines if abs(y-row['y0'])<=4), '')
        if row['kind']=='head':
            if items: items=[]
            head=t; continue
        if not row['red']: continue
        for p in pieces_of(f,row):
            tid,sc = match(p)
            if tid: items.append((tid, names.get(tid)))
    for tid, nm in items:
        if tid in unnamed:
            ctx.setdefault(tid, []).append((head, tuple(x[1] for x in items)))
for tid, rows_ in sorted(ctx.items()):
    seen = sorted(set(rows_))
    print(tid, '出现', len(rows_), '次; 上下文', seen[:4])
