import numpy as np, cv2, json
from PIL import Image
import bounty, ocr, tracker_reader as tr
from vision import Frame

f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
print('templates/tracker 现有:', )
import os
print(sorted(x[:-4] for x in os.listdir('templates/tracker')))
lines = ocr.read_lines(f, tr.TRACK)
rows = tr._rows(f)
print('rows', [(r['y0'], r['kind'], 'red' if r['red'] else '', 'yellow' if r['yellow'] else '') for r in rows])
for y, t in lines:
    if t.strip(): print(round(y,1), repr(t))
mask = tr._red_mask(f.crop(tr.TRACK))
cols = mask.sum(axis=0); rowsum = mask.sum(axis=1)
print('red cols nonzero span', np.where(cols>0)[0][:3], np.where(cols>0)[0][-3:] if (cols>0).any() else None)
print('red rows nonzero span', np.where(rowsum>0)[0][:3], np.where(rowsum>0)[0][-3:] if (rowsum>0).any() else None)
Image.fromarray(mask).save('runs/track-red.png')
