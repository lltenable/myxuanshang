import time, numpy as np
from PIL import Image
from vision import Frame
import tracker_reader as reader
from rapidocr_onnxruntime import RapidOCR

print('=== GPU 模式 ===')
t0=time.time()
gpu = RapidOCR(det_use_cuda=True, cls_use_cuda=True, rec_use_cuda=True)
print('初始化耗时', round(time.time()-t0,1),'s')
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
img = np.asarray(Image.fromarray(f.rgb))
for i in range(3):
    t=time.time(); res,_ = gpu(img); dt=time.time()-t
    print(f'  第{i+1}次 {dt:.2f}s 条数={len(res or [])}')
for item in (res or [])[:6]:
    print('   ', item[1], round(float(item[2]),2))
