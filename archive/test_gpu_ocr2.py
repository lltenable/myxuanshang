import time, numpy as np, onnxruntime as ort
from PIL import Image
from vision import Frame
from rapidocr_onnxruntime import RapidOCR

def build(gpu: bool):
    kw = dict(det_model_path=None, rec_model_path=None, cls_model_path=None,
              det_use_cuda=gpu, rec_use_cuda=gpu, cls_use_cuda=gpu)
    return RapidOCR(**kw)

f = Frame('runs/liveverify/20261207-220841-998145/0020-tracker.png')
img = np.asarray(Image.fromarray(f.rgb))

for gpu in (True, False):
    tag = 'GPU' if gpu else 'CPU'
    try:
        t0=time.time(); eng = build(gpu); init=time.time()-t0
        # 看实际落到哪个 provider
        sess = None
        for attr in ('text_detector','text_recognizer','text_cls'):
            m = getattr(eng, attr, None)
            if m is None: continue
            for sub in ('session','ort_session','infer'):
                s = getattr(m, sub, None)
                if s is not None and hasattr(s,'get_providers'):
                    sess = s; break
            if sess: break
        prov = sess.get_providers() if sess else 'n/a'
        t=time.time(); res,_ = eng(img); dt=time.time()-t
        print(f'{tag}: init={init:.1f}s 单帧={dt:.2f}s providers={prov} 条数={len(res or [])}')
    except Exception as e:
        print(f'{tag}: 失败 {type(e).__name__}: {e}')
