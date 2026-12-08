import numpy as np
from PIL import Image
import tracker_reader as tr
from vision import Frame
from build_tracker_templates import red_mask, word_runs, tight
for name in ('0005-accept_receipt.png','0001-start.png'):
    f = Frame('runs/liveverify/20261207-220841-998145/' + name)
    print('==', name)
    for row in tr._rows(f):
        if not row['red']: continue
        band=(tr.TRACK[0], max(0,row['y0']-2), tr.TRACK[2], row['y1']+2)
        m=red_mask(f, band)
        print('  y',row['y0'],'runs',word_runs(m),'whole',tight(m).shape if tight(m) is not None else None)
