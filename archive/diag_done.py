from pathlib import Path
from PIL import Image
import numpy as np
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import pieces_of, red_mask, tight, TRACK

for name in ('0003-accept_receipt.png','0004-accept_baseline.png'):
    for p in list(Path('runs').rglob(name))[:2]:
        f = Frame(p)
        rows = reader._rows(f); lines = ocr.read_lines(f, TRACK)
        print('==', p.name)
        for row in rows:
            t = next((x for y,x in lines if abs(y-row['y0'])<=4), '')
            ps = pieces_of(f,row)
            print(f"  y={row['y0']:3d} {row['kind']:4s} red={row['red']} yellow={row.get('yellow')} pieces={[pp.shape for pp in ps]} ocr={t!r}")
