import json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
import bounty, ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, TPL, pieces_of

ids = {}
for png in sorted(OUT.glob('auto-*.png')):
    with Image.open(png) as im: ids[png.stem] = np.asarray(im.convert('L'))
def match(p):
    h,w=p.shape; best,sc=None,0.0
    for tid,tpl in ids.items():
        if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
        s=cv2.resize(p.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
        r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
        if r>sc: best,sc=tid,r
    return best,sc

# auto-11 / auto-08 出现的完整行文本 + 任务块标题
for target in ('auto-11','auto-08','auto-04','auto-16'):
    print('=====', target)
    n=0
    for path in sorted(Path('runs').rglob('*.png')):
        try: f=Frame(path)
        except Exception: continue
        rows=reader._rows(f); lines=ocr.read_lines(f, reader.TRACK)
        head=''
        for row in rows:
            t=next((x for y,x in lines if abs(y-row['y0'])<=4),'')
            if row['kind']=='head': head=t; continue
            if not row['red']: continue
            for p in pieces_of(f,row):
                tid,sc=match(p)
                if tid==target and n<5:
                    zoom=ocr.read_lines(f,(reader.TRACK[0],max(0,row['y0']-2),reader.TRACK[2],row['y1']+2),scale=8)
                    print(f"  {path.name} y={row['y0']} head={head!r} sc={sc:.2f} ocr8={zoom}")
                    n+=1
        if n>=5: break
