import numpy as np
from PIL import Image
from vision import Frame
from build_tracker_templates import red_mask, word_runs, tight
f = Frame('runs/refresh-audit/20261207-192433/after-1.png')
import tracker_reader as tr
for row in tr._rows(f):
    if not row['red']: continue
    band=(tr.TRACK[0], max(0,row['y0']-2), tr.TRACK[2], row['y1']+2)
    m=red_mask(f,band)
    print('y',row['y0'],'runs',word_runs(m))
    for a,b in word_runs(m):
        p=tight(m[:,a:b+1])
        print('   run',a,b,'-> shape',None if p is None else p.shape)
