import collections
from pathlib import Path
import numpy as np
from PIL import Image
import ocr, tracker_reader as reader
from vision import Frame
from build_tracker_templates import red_mask, word_runs, tight

cases = collections.Counter()
samples = []
for path in sorted(Path('runs').rglob('*.png')):
    try: f=Frame(path)
    except Exception: continue
    for row in reader._rows(f):
        if not row['red']: continue
        band=(reader.TRACK[0], max(0,row['y0']-2), reader.TRACK[2], row['y1']+2)
        m=red_mask(f,band)
        runs=word_runs(m)
        keep=[r for r in runs if tight(m[:, r[0]:r[1]+1]) is not None and tight(m[:, r[0]:r[1]+1]).shape[0]>=12 and tight(m[:, r[0]:r[1]+1]).shape[1]>=30]
        if not keep and len(samples) < 12:
            h=tight(m).shape if tight(m) is not None else None
            samples.append((path.name, row['y0'], runs, h, ocr.read_lines(f,(reader.TRACK[0],max(0,row['y0']-2),reader.TRACK[2],row['y1']+2),scale=4)))
            cases['empty']+=1
        elif not keep: cases['empty']+=1
print('空行样本:')
for s in samples: print('  ', s)
