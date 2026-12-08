"""ddddocr 的 ONNX 封装：把一张裁剪图识别成一行文字。

相比 Windows.Media.Ocr（会把中文读成「髡舞幻蝶」「狲尸」这类生僻字），
ddocr 在实机追踪栏上明显更准（实测「雪兽和老虎」「还是光舞幻蝶」都能读对）。

DLL 查找顺序：环境变量 DDOCR_DIR → 项目 tools/ddocr → 用户桌面 ddocr64位1.0版。
三个文件（ddocr64.dll / onnxruntime.dll / common_old.onnx）必须同目录。
"""
from __future__ import annotations

import ctypes
import io
import os
from pathlib import Path

from PIL import Image

_DIRS = [
    Path(os.environ["DDOCR_DIR"]) if os.environ.get("DDOCR_DIR") else None,
    Path(__file__).resolve().parent / "tools" / "ddocr",
    Path(r"C:\Users\Administrator\Desktop\ddocr64位1.0版"),
]
_dll = None


def _load():
    global _dll
    if _dll is not None:
        return _dll
    for folder in _DIRS:
        if folder is None:
            continue
        path = folder / "ddocr64.dll"
        if not path.exists():
            continue
        dll = ctypes.WinDLL(str(path))
        dll.InitModel.argtypes = [ctypes.c_int]
        dll.InitModel.restype = ctypes.c_int
        dll.Identify.argtypes = [ctypes.c_char_p, ctypes.c_int]
        dll.Identify.restype = ctypes.c_char_p
        dll.LastError.argtypes = []
        dll.LastError.restype = ctypes.c_char_p
        if dll.InitModel(1) != 1:
            raise RuntimeError(f"ddocr 初始化失败: {dll.LastError()}")
        _dll = dll
        return dll
    raise FileNotFoundError("找不到 ddocr64.dll（放到 tools/ddocr 或设 DDOCR_DIR）")


def available() -> bool:
    try:
        _load()
        return True
    except Exception:
        return False


def read(rgb) -> str:
    """RGB numpy 数组 -> 识别出的字符串；失败返回空串。"""
    dll = _load()
    buffer = io.BytesIO()
    Image.fromarray(rgb).save(buffer, format="PNG")
    data = buffer.getvalue()
    result = dll.Identify(data, len(data))
    return (result or b"").decode("utf-8", "ignore")
