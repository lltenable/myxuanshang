import onnxruntime as o
print('version', o.__version__)
print('providers', o.get_available_providers())
try:
    import onnxruntime.capi._pybind_state as st
except Exception:
    pass
import os
print('CUDA_PATH', os.environ.get('CUDA_PATH'))
print('PATH cuda entries:', [p for p in os.environ.get('PATH','').split(';') if 'CUDA' in p.upper() or 'cudnn' in p.lower()][:5])
