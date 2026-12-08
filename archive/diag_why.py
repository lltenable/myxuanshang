import json, collections
from pathlib import Path
import numpy as np, cv2
from PIL import Image
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import pieces_of, OUT, red_mask

ids = {}
man = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
for m in man:
    with Image.open(OUT/f"{m['name']}.png") as im: ids[m['name']] = np.asarray(im.convert('L'))
name_of = {m['name']: (m.get('label') if not m.get('label','').startswith('auto') else None) for m in man}

def match(piece):
    h,w=piece.shape; best,score=None,0.0
    for tid,tpl in ids.items():
        if abs(tpl.shape[1]-w)>8 or abs(tpl.shape[0]-h)>3: continue
        s=cv2.resize(piece.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
        r=float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max())
        if r>score: best,score=tid,r
    return (best if score>=0.86 else None),round(score,3)

stats = collections.Counter(); why = collections.Counter()
for path in sorted(Path('runs').rglob('*.png')):
    try: f=Frame(path)
    except Exception: continue
    rows = reader._rows(f)
    for row in rows:
        if not row['red']: continue
        band=(reader.TRACK[0], max(0,row['y0']-2), reader.TRACK[2], row['y1']+2)
        m=red_mask(f,band)
        cols=np.where(m.sum(axis=0)>0)[0]
        stats['red_rows']+=1
        if len(cols)==0: why['no_cols']+=1; continue
        stats['span_%d'%(cols[-1]-cols[0])]+=1
        pieces = pieces_of(f,row)
        stats['pieces_%d'%len(pieces)]+=1
        for p in pieces:
            h,w=p.shape
            stats['hw_%dx%d'%(w,h)]+=1
            tid,s = match(p)
            if tid is None: why['nohit_w%d_h%d'%(w,h)]+=1
print(stats.most_common(12))
print(why.most_common(12))
