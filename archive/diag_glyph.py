import numpy as np, cv2, json
from PIL import Image
from build_tracker_templates import OUT, red_mask, tight
from vision import Frame
import tracker_reader as reader

# 已知模板 auto-00 = 光舞幻蝶 69x17
ids={}
man={m['name']:m for m in json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))}
with Image.open(OUT/'auto-00.png') as im:
    tpl=np.asarray(im.convert('L'))
print('tpl', tpl.shape, 'nonzero cols', np.where(tpl.sum(axis=0)>0)[0][[0,-1]])
f=Frame('runs/liveverify/20261207-220841-998145/0001-start.png')
row=[r for r in reader._rows(f) if r['red']][1]
band=(reader.TRACK[0], max(0,row['y0']-2), reader.TRACK[2], row['y1']+2)
m=red_mask(f,band); p=tight(m)
print('live piece', p.shape)
print('tpl  sum', int(tpl.sum()), 'live sum', int(p.sum()))
# 直接比
s=cv2.resize(p.astype(np.float32),(tpl.shape[1],tpl.shape[0]),interpolation=cv2.INTER_AREA)
print('score', round(float(cv2.matchTemplate(s,tpl.astype(np.float32),cv2.TM_CCOEFF_NORMED).max()),3))
# 逐字切：按列间隙分组
cols=(tpl.sum(axis=0)>0).astype(np.uint8)
gaps=[i for i in range(1,len(cols)) if cols[i]==1 and cols[i-1]==0]
print('tpl glyph starts', gaps)
cols2=(p.sum(axis=0)>0).astype(np.uint8)
gaps2=[i for i in range(1,len(cols2)) if cols2[i]==1 and cols2[i-1]==0]
print('live glyph starts', gaps2)
