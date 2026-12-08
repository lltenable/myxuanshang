import os, sys, glob, time
from pathlib import Path
import numpy as np, onnxruntime as ort

site = Path(sys.prefix) / 'Lib' / 'site-packages' / 'nvidia'
dirs = []
for d in site.glob('*/bin'):
    dirs.append(str(d))
    os.add_dll_directory(str(d))
os.environ['PATH'] = ';'.join(dirs + [os.environ.get('PATH','')])
print('DLL 目录:', [Path(d).parent.name for d in dirs])
print('可用 providers:', ort.get_available_providers())
so = ort.SessionOptions()
try:
    sess = ort.InferenceSession(None, so, providers=['CUDAExecutionProvider'])
except Exception as e:
    print('空模型测试跳过:', type(e).__name__)

from PIL import Image
from vision import Frame
from rapidocr_onnxruntime import RapidOCR
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
img = np.asarray(Image.fromarray(f.rgb))
t0=time.time()
eng = RapidOCR(det_model_path=None, rec_model_path=None, cls_model_path=None,
               det_use_cuda=True, rec_use_cuda=True, cls_use_cuda=True)
print('init', round(time.time()-t0,1),'s')
for i in range(3):
    t=time.time(); res,_=eng(img); print(f'  第{i+1}次 {time.time()-t:.2f}s 条数={len(res or [])}')
print('样例:', [(r[1], round(float(r[2]),2)) for r in (res or [])[:5]])
