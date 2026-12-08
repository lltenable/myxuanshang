import json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, pieces_of

man = {m['name']:m for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))}
ids={}
for n in man:
    with Image.open(OUT/f"{n}.png") as im: ids[n]=np.asarray(im.convert('L'))
def match(p):
    h,w=p.shape; best,sc=None,0.0
    for tid,tpl in ids.items():
        if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
        s=cv2.resize(p.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
        r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
        if r>sc: best,sc=tid,r
    return best,round(sc,3)

# 找出含「野兽骚动」任务块的帧，打印每行匹配结果与 6x OCR
hits=0
for path in sorted(Path('runs').rglob('*tracker.png')):
    try:
        f=Frame(path)
    except Exception:
        continue
    rows=reader._rows(f); lines=ocr.read_lines(f, reader.TRACK)
    head=''
    for row in rows:
        t=next((x for y,x in lines if abs(y-row['y0'])<=4),'')
        if row['kind']=='head': head=t; continue
        if not row['red']: continue
        for p in pieces_of(f,row):
            tid,sc=match(p)
            if head and ('野兽' in head or '骚动' in head):
                zoom=ocr.read_lines(f,(reader.TRACK[0],max(0,row['y0']-2),reader.TRACK[2],row['y1']+2),scale=6)
                print(f"{path.name} y={row['y0']} piece={p.shape} tid={tid} sc={sc} head={head!r} ocr6={zoom}")
                hits+=1
    if hits>25: break
