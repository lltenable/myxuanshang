"""OCR 兜底层：只用来读动态文字——击杀进度 x/y 和「完成」标记。

固定界面、怪物名、地图名仍然走 vision.py 的找图 / 找色 / 固定坐标。
实测分工（同一张追踪栏截图）：
  * 数字 0/15、12/15 和「完成」—— OCR 读得准
  * 怪物名 —— OCR 不可靠（蜜蜂→「丰」、九里弹蜂→「冗里詳蜂」），不要用它认怪物
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / 'ocr.ps1'

PROGRESS = re.compile(r'(\d+)\s*/\s*(\d+)')
DONE = re.compile(r'完\s*成')
# OCR 会把斜杠认成全角，也会带出各种括号和分隔符，先归一化再匹配
NOISE = re.compile(r'[（）()【】\[\]·．,，\s]')
NORMALIZE = str.maketrans({'／': '/', '—': '-', '－': '-', 'Ｏ': '0', 'Ｏ': '0'})


def ocr_words(image):
    """对一张 PIL 图做 OCR，返回词级 [(text, x, y, w, h)]（图像自身坐标）。"""
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as handle:
        path = Path(handle.name)
    try:
        image.save(path)
        output = subprocess.check_output(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-File', str(SCRIPT), str(path)],
            stderr=subprocess.STDOUT, timeout=60)
        lines = json.loads(output.decode('utf-8'))
    finally:
        path.unlink(missing_ok=True)
    words = []
    for line in lines or []:
        for word in line.get('words', []):
            words.append((word['text'], word['x'], word['y'], word['w'], word['h']))
    return words


_rapid_engine = None


def _rapid():
    """RapidOCR（PP-OCR ONNX）单例；不可用时返回 None。

    必须走 ocr_gpu.engine()：它会先把 venv 里 nvidia/*/bin 注册进 DLL 搜索路径，
    否则 onnxruntime-gpu 找不到 cublasLt64_12.dll，静默回退 CPU（实测 1.2s/帧 → GPU 约 0.3s）。
    """
    global _rapid_engine
    if _rapid_engine is None:
        import ocr_gpu
        _rapid_engine = ocr_gpu.engine()
    return _rapid_engine


def read_lines_rapid(frame, box, tol=14):
    """RapidOCR 识别一整块区域，按纵向聚成行，返回 [(y 屏幕坐标, 文字)]。

    相比 Windows.Media.Ocr，实机追踪栏上中文准得多（实测「雪兽和老虎」「还是光舞幻蝶」
    「蓝怒雪兽」都能读对，Windows 会读成「唐和老」「髡舞幻蝶」「空」）。
    它自带文本检测，名字和进度会被拆成两个框，这里按 y 近邻合并回同一行。
    失败时回退 Windows OCR。
    """
    try:
        engine = _rapid()
    except Exception:
        return read_lines(frame, box)
    try:
        result, _elapse = engine(frame.crop(box))
    except Exception:
        return read_lines(frame, box)
    if not result:
        return []
    items = []
    for points, text, _score in result:
        x = min(p[0] for p in points)
        y = min(p[1] for p in points)
        items.append((box[1] + y, box[0] + x, str(text).replace(' ', '')))
    items.sort()
    lines = []
    for y, x, text in items:
        if lines and abs(y - lines[-1][0]) <= tol:
            lines[-1][1].append((x, text))
        else:
            lines.append((y, [(x, text)]))
    return [(y, ''.join(t for _x, t in sorted(words))) for y, words in lines]


def read_lines_safe(frame, box, scale=3, tol=12):
    """read_lines 的容错包装：Windows OCR 偶发返回非零退出码，
    一次识别失败不该让整轮验收崩掉，读不到就当作这一区没有文字。"""
    try:
        return read_lines(frame, box, scale=scale, tol=tol)
    except Exception:
        return []


def read_lines(frame, box, scale=3, tol=12):
    """OCR 一整块区域，按纵向聚成行，返回 [(y 屏幕坐标, 文字)]。

    整块识别比逐行识别稳得多：单行裁剪太扁，OCR 经常直接返回空。
    """
    x0, y0 = box[0], box[1]
    crop = Image.fromarray(frame.crop(box))
    big = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
    items = sorted((y0 + y / scale, x0 + x / scale, text.translate(NORMALIZE))
                   for text, x, y, _w, _h in ocr_words(big))
    lines = []
    for y, x, text in items:
        if lines and abs(y - lines[-1][0]) <= tol:
            lines[-1][1].append((x, text))
        else:
            lines.append((y, [(x, text)]))
    return [(y, ''.join(text for _x, text in sorted(words))) for y, words in lines]


def line_for(lines, y0, y1):
    """取落在 [y0, y1] 行区间里的那条 OCR 文字，没有返回 ''。"""
    for y, text in lines:
        if y0 - 6 <= y <= y1 + 6:
            return text
    return ''


def parse_progress(text):
    """从一行文字里取出 (已有, 需要)，读不出返回 None。"""
    match = PROGRESS.search(NOISE.sub('', text.translate(NORMALIZE)))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def is_done(text):
    return bool(DONE.search(text))
