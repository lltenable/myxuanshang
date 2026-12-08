import numpy as np
from PIL import Image
import tracker_reader as tr
from vision import Frame
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
rows = tr._rows(f)
row = [r for r in rows if r['red']][0]
band = (tr.TRACK[0], row['y0'], tr.TRACK[2], row['y1'])
rgb = f.crop(band).astype(np.int32)
r,g,b = rgb[...,0],rgb[...,1],rgb[...,2]
mask = (r>150)&(g<110)&(b<110)
print('tight mask px', int(mask.sum()), 'color stats of masked px:')
for ch,name in ((r,'R'),(g,'G'),(b,'B')):
    v = ch[mask]
    print(f'  {name}: min={v.min()} p10={np.percentile(v,10):.0f} med={np.median(v):.0f} max={v.max()}')
loose = (r>90)&(r-g>35)&(r-b>35)
print('loose mask px', int(loose.sum()), 'ratio', round(float(loose.sum())/max(1,mask.sum()),2))
for name,m in (('tight',mask),('loose',loose)):
    cols = np.where(m.sum(axis=0)>0)[0]
    print(f'  {name} width span', cols[0] if len(cols) else None, cols[-1] if len(cols) else None, 'count cols', len(cols))
