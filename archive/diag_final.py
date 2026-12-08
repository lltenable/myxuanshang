import json
import numpy as np, cv2
from PIL import Image
import tracker_reader as tr
from vision import Frame
from build_tracker_templates import pieces_of, OUT

ids={}
man={m['name']:m for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))}
for n in man:
    with Image.open(OUT/f"{n}.png") as im: ids[n]=np.asarray(im.convert('L'))
f = Frame('runs/liveverify/20261207-220841-998145/0001-start.png')
for row in tr._rows(f):
    if not row['red']: continue
    for p in pieces_of(f,row):
        h,w=p.shape
        sc=[]
        for tid,tpl in ids.items():
            if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
            s=cv2.resize(p.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
            r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
            sc.append((round(r,3),tid))
        sc.sort(reverse=True)
        print('y',row['y0'],'shape',p.shape,'top3',sc[:3])
print('--- 模板清单 ---')
for n,m in sorted(man.items()):
    print(n, m['w'],'x',m['h'], 'n=',m['count'], 'label=',m['label'])
