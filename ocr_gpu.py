"""PP-OCR（RapidOCR + onnxruntime-gpu）后端，跑在显卡上。

为什么需要这个文件：
    onnxruntime-gpu 不随包附带 CUDA/cuDNN，本机 CUDA 13.4 驱动 ≠ ORT 需要的 CUDA 12 运行库，
    所以必须在 import onnxruntime 之前把 venv 里的 nvidia/*/bin 注册进 DLL 搜索路径，
    否则 CUDAExecutionProvider 加载失败、静默回退到 CPU。
    PyCharm 里直接点运行也要走这里，不能靠外部脚本设环境变量。

用法：
    from ocr_gpu import read_lines, available
    if available(): lines = read_lines(frame, box)
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

_DLL_READY = False
_ENGINE = None
_LOCK = threading.Lock()


def _register_cuda_dlls() -> None:
    """把 venv 里由 pip 安装的 CUDA 12 运行库目录加入 DLL 搜索路径。"""
    global _DLL_READY
    if _DLL_READY:
        return
    _DLL_READY = True
    root = Path(sys.prefix) / 'Lib' / 'site-packages' / 'nvidia'
    if not root.exists():
        return
    dirs = [str(d) for d in root.glob('*/bin') if d.is_dir()]
    for d in dirs:
        try:
            os.add_dll_directory(d)
        except (AttributeError, OSError):
            pass
    if dirs:
        os.environ['PATH'] = ';'.join(dirs + [os.environ.get('PATH', '')])


def engine():
    """懒加载 RapidOCR。三个模块的 use_cuda 已在 config.yaml 里打开。"""
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _LOCK:
        if _ENGINE is None:
            _register_cuda_dlls()
            from rapidocr_onnxruntime import RapidOCR
            _ENGINE = RapidOCR()
    return _ENGINE


def available() -> bool:
    """环境里有没有装 RapidOCR。"""
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def providers() -> list[list[str]]:
    """诊断用：返回各模块实际使用的 provider 列表。"""
    found: list[list[str]] = []

    def walk(obj, depth=0, seen=None):
        if depth > 3 or obj is None:
            return
        seen = seen or set()
        if id(obj) in seen:
            return
        seen.add(id(obj))
        if hasattr(obj, 'get_providers'):
            found.append(list(obj.get_providers()))
            return
        for key in ('session', 'ort_session', '_session', 'infer', 'model', 'net', 'sess'):
            sub = getattr(obj, key, None)
            if sub is not None:
                walk(sub, depth + 1, seen)

    eng = engine()
    for attr in ('text_detector', 'text_recognizer', 'text_cls'):
        mod = getattr(eng, attr, None)
        if mod is not None:
            walk(mod)
    return found


def read_words(image, use_gpu: bool = True):
    """对一张 PIL 图做识别，返回 [(text, x, y, w, h)]，坐标是图像自身坐标。"""
    import numpy as np
    eng = engine()
    result, _elapse = eng(np.asarray(image))
    words = []
    for item in result or []:
        pts, text, score = item[0], item[1], item[2]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        words.append((str(text), int(min(xs)), int(min(ys)),
                      int(max(xs) - min(xs)), int(max(ys) - min(ys))))
    return words
