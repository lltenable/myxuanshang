import json, itertools
import numpy as np, cv2
from PIL import Image
from build_tracker_templates import OUT

man = {m['name']:m for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))}
ids={}
for n in man:
    with Image.open(OUT/f"{n}.png") as im: ids[n]=np.asarray(im.convert('L'))
def sim(a,b):
    w=max(a.shape[1],b.shape[1]); h=17
    ra=cv2.resize(a.astype(np.float32),(w,h)); rb=cv2.resize(b.astype(np.float32),(w,h))
    return round(float(cv2.matchTemplate(ra,rb,cv2.TM_CCOEFF_NORMED).max()),3)
# 未定名的与所有已定名的比一遍
unnamed=['auto-04','auto-08','auto-11','auto-16','auto-21','auto-24','auto-25','auto-27','auto-28','auto-29','auto-30','auto-31','auto-32','auto-26']
named=[n for n,m in man.items() if m['label'] and not m['label'].startswith('auto')]
for u in unnamed:
    if u not in ids: continue
    sc=sorted(((sim(ids[u],ids[n]), n, man[n]['label']) for n in named), reverse=True)
    print(u, man[u]['w'],'x',man[u]['h'], '->', sc[:3])
