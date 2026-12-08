from rapidocr_onnxruntime import RapidOCR
import sys, time
print('rapidocr import OK', flush=True)
engine = RapidOCR()
print('engine ready', flush=True)
from PIL import Image
import numpy as np
from vision import Frame
import tracker_reader as reader
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
box = reader.TRACK
crop = f.crop(box)
im = Image.fromarray(crop)
im = im.resize((im.width*2, im.height*2), Image.LANCZOS)
t0=time.time()
res, elapse = engine(np.asarray(im))
print('耗时', round(time.time()-t0,2), 's')
if res:
    for item in res:
        print('  ', item[1], round(float(item[2]),3), [int(v) for v in item[0][0]])
