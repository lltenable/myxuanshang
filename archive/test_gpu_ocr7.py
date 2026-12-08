import os, sys, time
from pathlib import Path
import numpy as np
site = Path(sys.prefix) / 'Lib' / 'site-packages' / 'nvidia'
for d in site.glob('*/bin'):
    os.add_dll_directory(str(d)); os.environ['PATH'] = str(d) + ';' + os.environ.get('PATH','')
from vision import Frame
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
img = np.asarray(Image.fromarray(f.rgb))
eng = RapidOCR(det_model_path=None, rec_model_path=None, cls_model_path=None,
               det_use_cuda=True, rec_use_cuda=True, cls_use_cuda=True)
found = []
def walk(obj, depth=0, seen=None):
    if depth > 3 or obj is None: return
    seen = seen or set()
    if id(obj) in seen: return
    seen.add(id(obj))
    if hasattr(obj, 'get_providers'):
        found.append(list(obj.get_providers())); return
    for k in ('session','ort_session','_session','infer','model','net','sess'):
        v = getattr(obj, k, None)
        if v is not None: walk(v, depth+1, seen)
for attr in ('text_detector','text_recognizer','text_cls'):
    m = getattr(eng, attr, None)
    if m is not None: walk(m)
print('PROVIDERS=', found, flush=True)
t=time.time(); eng(img); print('WARMUP', round(time.time()-t,1), flush=True)
print('MARKER_READY', flush=True)
time.sleep(150)
print('DONE', flush=True)
