import pathlib, numpy as np
from vision import Frame
import tracker_reader as tr
from build_tracker_templates import red_mask, word_runs, tight
for p in pathlib.Path('runs').rglob('cont-0-before.png'):
    f = Frame(p); print('==', p)
    for row in tr._rows(f):
        if not row['red']: continue
        band=(tr.TRACK[0], max(0,row['y0']-2), tr.TRACK[2], row['y1']+2)
        m=red_mask(f,band)
        rs=word_runs(m)
        print(' y',row['y0'],'runs',rs,[tight(m[:,a:b+1]).shape if tight(m[:,a:b+1]) is not None else None for a,b in rs])
