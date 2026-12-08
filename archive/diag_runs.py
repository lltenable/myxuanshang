import numpy as np
from PIL import Image
import tracker_reader as tr
from vision import Frame
from build_tracker_templates import red_mask, word_runs
f = Frame('runs/after-1.png') if False else None
import pathlib
p = list(pathlib.Path('runs').rglob('after-1.png'))[0]
f = Frame(p)
rows = tr._rows(f)
print('file', p)
for row in rows:
    if not row['red']: continue
    band = (tr.TRACK[0], max(0,row['y0']-2), tr.TRACK[2], row['y1']+2)
    m = red_mask(f, band)
    runs = word_runs(m)
    print(' row y=', row['y0'], 'runs=', runs, 'widths=', [b-a for a,b in runs])
