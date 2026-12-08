import os, sys, time
from pathlib import Path
import numpy as np, onnxruntime as ort
site = Path(sys.prefix) / 'Lib' / 'site-packages' / 'nvidia'
for d in site.glob('*/bin'):
    os.add_dll_directory(str(d)); os.environ['PATH'] = str(d) + ';' + os.environ.get('PATH','')
print('ORT', ort.__version__, ort.get_available_providers())
from PIL import Image
from vision import Frame
from rapidocr_onnxruntime import RapidOCR
f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
img = np.asarray(Image.fromarray(f.rgb))
t0=time.time()
eng = RapidOCR(det_model_path=None, rec_model_path=None, cls_model_path=None,
               det_use_cuda=True, rec_use_cuda=True, cls_use_cuda=True)
print('init', round(time.time()-t0,1),'s')
for name in ('text_detector','text_recognizer','text_cls'):
    m = getattr(eng, name, None)
    if m is None: continue
    for attr in ('session','ort_session','infer','session_det','session_rec'):
        s = getattr(m, attr, None)
        if s is not None and hasattr(s,'get_providers'):
            print(f'  {name}.{attr} providers=', s.get_providers()); break
for i in range(3):
    t=time.time(); res,_=eng(img); print(f'  第{i+1}次 {time.time()-t:.2f}s 条数={len(res or [])}')
print('样例:', [(r[1], round(float(r[2]),2)) for r in (res or [])[:5]])
