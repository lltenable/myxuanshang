from rapidocr_onnxruntime import RapidOCR
import numpy as np
from PIL import Image
from vision import Frame
import tracker_reader as reader
e = RapidOCR()
# 对比 1: 只喂追踪栏
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
crop = Image.fromarray(f.crop(reader.TRACK)); crop = crop.resize((crop.width*2, crop.height*2), Image.LANCZOS)
r1,_ = e(np.asarray(crop))
print('仅追踪栏:', [(i[1], round(float(i[2]),2)) for i in (r1 or [])][:8])
# 对比 2: 喂整帧
r2,_ = e(np.asarray(Image.fromarray(f.rgb)))
print('整帧:')
for i in (r2 or []):
    if '蜂' in i[1] or '雪鼠' in i[1] or '獠牙' in i[1] or '仙人掌' in i[1]:
        print('   ', i[1], round(float(i[2]),3))
