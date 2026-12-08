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
t0=time.time(); eng = RapidOCR(); init=time.time()-t0
found=[]
def walk(obj, depth=0, seen=None):
    if depth>3 or obj is None: return
    seen = seen or set()
    if id(obj) in seen: return
    seen.add(id(obj))
    if hasattr(obj,'get_providers'): found.append(list(obj.get_providers())); return
    for k in ('session','ort_session','_session','infer','model','net','sess'):
        v = getattr(obj,k,None)
        if v is not None: walk(v, depth+1, seen)
for a in ('text_detector','text_recognizer','text_cls'):
    m = getattr(eng,a,None)
    if m is not None: walk(m)
print('INIT', round(init,1),'s')
print('PROVIDERS:', found)
t=time.time(); eng(img); print('WARMUP', round(time.time()-t,1),'s')
times=[]
for i in range(5):
    t=time.time(); res,_=eng(img); times.append(time.time()-t)
print('单帧耗时', [round(x,3) for x in times], '平均', round(sum(times)/len(times),3))
print('条数', len(res or []))
print('样例', [(r[1], round(float(r[2]),2)) for r in (res or [])[:6]])
