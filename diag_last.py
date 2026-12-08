import numpy as np
from pathlib import Path
from PIL import Image
import tracker_reader as reader, ocr
from vision import Frame
from build_tracker_templates import pieces_of, red_mask, tight, TRACK

for name, y in (('0001-start.png', 649), ('0003-accept_receipt.png', 615)):
    hits = list(Path('runs').rglob(name))
    for p in hits[:3]:
        try: f = Frame(p)
        except Exception: continue
        for row in reader._rows(f):
            if row['y0'] != y: continue
            band=(TRACK[0], max(0,y-2), TRACK[2], row['y1']+2)
            m=red_mask(f,band)
            print(p.name, 'y', y, 'row kind', row['kind'], 'red', row['red'], 'yellow', row.get('yellow'))
            print('   pieces', [pp.shape for pp in pieces_of(f,row)])
            print('   ocr full', ocr.read_lines(f,(TRACK[0],y-4,TRACK[2],row['y1']+4)))
            Image.fromarray(tight(m)).save(f'runs/inspect-{y}.png')
