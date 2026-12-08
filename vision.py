"""无 OCR 的找图 / 找色识别核心。

三类原语：
  1. 找图  —— 二值文字掩码上的归一化互相关（matchTemplate），对文字颜色和底色变化不敏感
  2. 找色  —— 区域均值 / 像素分类（绿按钮、红字、蓝字、黄字、标题行、摘要行）
  3. 固定坐标 —— 界面骨架（面板、按钮、列表行距）直接写死

性能约定：**所有识别调用都必须传入 box**，掩码只在该区域内计算，不做整屏运算。
这样既避免误命中，也让单次识别保持在亚毫秒到毫秒级。

模板分两类：
  templates/word/*.png  二值掩码（255=文字），只保留字形，用于找字词
  templates/ui/*.png    RGB 裁剪，保留颜色，用于带底色的界面元素
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
WORD_DIR = ROOT / 'templates' / 'word'
UI_DIR = ROOT / 'templates' / 'ui'
SIZE = (1600, 900)

# 文字掩码的绝对亮度阈值。游戏内正文文字亮度普遍 >150，面板底色 <120。
BRIGHT = 150
# 亮底面板（悬赏详情、任务清单）需要更高的阈值才能把文字和底色分开
BRIGHT_LIGHT = 200
# 归一化互相关命中阈值
WORD_THR = 0.72
UI_THR = 6.0


class Hit:
    __slots__ = ('score', 'x', 'y', 'w', 'h')

    def __init__(self, score, x, y, w, h):
        self.score, self.x, self.y, self.w, self.h = float(score), int(x), int(y), int(w), int(h)

    @property
    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    @property
    def box(self):
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    def __repr__(self):
        return f'Hit({self.score:.3f}, {self.x}, {self.y}, {self.w}x{self.h})'


@lru_cache(maxsize=1)
def word_index():
    """模板索引：名称 -> 亮度阈值。构建时写入 templates/word/index.json。"""
    path = WORD_DIR / 'index.json'
    if not path.exists():
        return {}
    import json
    return json.loads(path.read_text(encoding='utf-8'))


@lru_cache(maxsize=512)
def word_template(name):
    """读取二值文字模板，返回 (mask, 宽, 高)。"""
    path = WORD_DIR / f'{name}.png'
    if not path.exists():
        raise FileNotFoundError(f'缺少文字模板 {path.name}')
    with Image.open(path) as image:
        array = np.asarray(image.convert('L'))
    return ((array > 127) * 255).astype(np.uint8)


@lru_cache(maxsize=512)
def _blurred_word(name):
    """模糊后的文字模板。同一行文字在不同亚像素位置抗锯齿略有差异，
    先做 3×3 高斯模糊可以显著提高命中率（实测 0.615 → 0.748）。"""
    return cv2.GaussianBlur(word_template(name).astype(np.float32), (3, 3), 0)


@lru_cache(maxsize=256)
def ui_template(name):
    """读取 RGB 界面模板。"""
    path = UI_DIR / f'{name}.png'
    if not path.exists():
        raise FileNotFoundError(f'缺少界面模板 {path.name}')
    with Image.open(path) as image:
        return np.asarray(image.convert('RGB'))


def _clip(box):
    x0, y0, x1, y1 = box
    return (max(0, int(x0)), max(0, int(y0)), min(SIZE[0], int(x1)), min(SIZE[1], int(y1)))


class Frame:
    """一帧 1600×900 的游戏画面。所有识别接口都必须限定 box。"""

    def __init__(self, image):
        if isinstance(image, (str, Path)):
            with Image.open(image) as opened:
                rgb = np.asarray(opened.convert('RGB'))
        elif isinstance(image, Image.Image):
            rgb = np.asarray(image.convert('RGB'))
        else:
            rgb = np.asarray(image)
        if rgb.shape[0] != SIZE[1] or rgb.shape[1] != SIZE[0]:
            raise RuntimeError(f'预期 1600×900，实际 {rgb.shape[1]}×{rgb.shape[0]}')
        self.rgb = np.ascontiguousarray(rgb)
        self._masks = {}

    # ---------- 基础访问 ----------
    def crop(self, box):
        x0, y0, x1, y1 = _clip(box)
        return self.rgb[y0:y1, x0:x1]

    def mean(self, box):
        r, g, b = self.crop(box).reshape(-1, 3).mean(axis=0)
        return float(r), float(g), float(b)

    def mask_of(self, box, thr=BRIGHT, invert=False, rel=None):
        """只在该区域内生成亮字掩码。

        thr  绝对亮度阈值（默认 150）
        rel  相对阈值：取区域内中位数 + rel。亮底面板里灰字比白字暗，
             绝对阈值会漏掉灰字，用相对阈值更稳。
        """
        x0, y0, x1, y1 = _clip(box)
        peak = self.rgb[y0:y1, x0:x1].max(axis=2)
        level = int(np.median(peak)) + rel if rel is not None else thr
        m = ((peak > level) * 255).astype(np.uint8)
        return (255 - m) if invert else m

    # ---------- 找图：文字 ----------
    def find(self, name, box, thr=WORD_THR, limit=1, invert=False, rel=None):
        """在 box 内找文字模板，返回最佳命中或 None。

        掩码亮度阈值自动取模板构建时的阈值（index.json），保证模板与搜索口径一致。
        """
        hits = self.find_all(name, box, thr, invert=invert, limit=limit, rel=rel)
        return hits[0] if hits else None

    def find_all(self, name, box, thr=WORD_THR, gap=6, limit=0, invert=False, rel=None):
        """在 box 内找文字模板的全部命中，按分数降序。"""
        tpl = word_template(name)
        th, tw = tpl.shape
        x0, y0, x1, y1 = _clip(box)
        level = word_index().get(name, BRIGHT)
        region = self.mask_of((x0, y0, x1, y1), level, invert=invert, rel=rel)
        if region.shape[0] < th or region.shape[1] < tw:
            return []
        result = cv2.matchTemplate(
            cv2.GaussianBlur(region.astype(np.float32), (3, 3), 0), _blurred_word(name),
            cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= thr)
        if len(ys) == 0:
            return []
        order = np.argsort(-result[ys, xs])
        hits, taken = [], []
        for i in order:
            x, y = int(xs[i]), int(ys[i])
            # 去重必须用同一坐标系比较，这里统一用区域内的相对坐标
            if all(abs(x - a) > gap or abs(y - b) > gap for a, b in taken):
                taken.append((x, y))
                hits.append(Hit(result[y, x], x + x0, y + y0, tw, th))
                if limit and len(hits) >= limit:
                    break
        return hits

    def has(self, name, box, thr=WORD_THR, invert=False, rel=None):
        return self.find(name, box, thr, invert=invert, rel=rel) is not None

    def count(self, name, box, thr=WORD_THR, rel=None):
        return len(self.find_all(name, box, thr, rel=rel))

    # ---------- 找图：任意掩码模板 ----------
    def find_mask(self, tpl, box, rel=None, thr=0.60, limit=1, thr_abs=BRIGHT):
        """用任意二值掩码模板在 box 内匹配，返回 Hit 列表。

        任务身份识别用：模板是接单时从榜单裁下来的标题掩码。
        跨面板比对（榜单→追踪栏、榜单详情→NPC 对话详情）字号一致时可直接命中。
        """
        th, tw = tpl.shape
        x0, y0, x1, y1 = _clip(box)
        region = self.mask_of((x0, y0, x1, y1), thr_abs, rel=rel)
        if region.shape[0] < th or region.shape[1] < tw:
            return []
        result = cv2.matchTemplate(region, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= thr)
        if len(ys) == 0:
            return []
        order = np.argsort(-result[ys, xs])
        hits, taken = [], []
        for i in order:
            x, y = int(xs[i]), int(ys[i])
            if all(abs(x - a) > 6 or abs(y - b) > 6 for a, b in taken):
                taken.append((x, y))
                hits.append(Hit(result[y, x], x + x0, y + y0, tw, th))
                if limit and len(hits) >= limit:
                    break
        return hits

    # ---------- 找图：任意模板（灰度互相关）----------
    def find_gray(self, tpl_gray, box, thr=0.70, limit=1):
        """用任意灰度模板在 box 内匹配，返回 Hit 列表。

        用于任务身份识别：任务名模板是接单时从榜单裁下来的，不是固定模板库里的。
        灰度归一化互相关对亮度变化不敏感，适合跨面板（榜单/追踪栏/NPC 清单）比对。
        """
        th, tw = tpl_gray.shape
        x0, y0, x1, y1 = _clip(box)
        region = cv2.cvtColor(self.rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY)
        if region.shape[0] < th or region.shape[1] < tw:
            return []
        result = cv2.matchTemplate(region, tpl_gray, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= thr)
        if len(ys) == 0:
            return []
        order = np.argsort(-result[ys, xs])
        hits, taken = [], []
        for i in order:
            x, y = int(xs[i]), int(ys[i])
            if all(abs(x - a) > 6 or abs(y - b) > 6 for a, b in taken):
                taken.append((x, y))
                hits.append(Hit(result[y, x], x + x0, y + y0, tw, th))
                if limit and len(hits) >= limit:
                    break
        return hits

    # ---------- 找图：界面元素 ----------
    def ui(self, name, box, tol=UI_THR):
        """带底色的固定界面元素：RGB 平均绝对差，各通道均值都要 <= tol。"""
        try:
            reference = ui_template(name)
        except FileNotFoundError:
            return False
        region = self.crop(box)
        if region.shape != reference.shape:
            return False
        return float(np.abs(region.astype(np.int16) - reference.astype(np.int16)).mean(axis=(0, 1)).max()) <= tol

    def locate(self, name, box, thr=0.90):
        """在 box 内搜索位置不固定的界面元素（场景物体），返回 Hit 或 None。

        场景里的物体（如告示板）屏幕坐标会随镜头浮动，不能用固定框比对，
        所以这里用灰度归一化互相关在 box 内滑动搜索。
        """
        try:
            reference = ui_template(name)
        except FileNotFoundError:
            return None
        tpl = cv2.cvtColor(reference, cv2.COLOR_RGB2GRAY)
        x0, y0, x1, y1 = _clip(box)
        region = cv2.cvtColor(self.rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY)
        if region.shape[0] < tpl.shape[0] or region.shape[1] < tpl.shape[1]:
            return None
        result = cv2.matchTemplate(region, tpl, cv2.TM_CCOEFF_NORMED)
        _, best, _, loc = cv2.minMaxLoc(result)
        if best < thr:
            return None
        return Hit(best, x0 + loc[0], y0 + loc[1], tpl.shape[1], tpl.shape[0])

    # ---------- 找色 ----------
    def green(self, box):
        """绿色按钮：G>105 且 G 比 R、B 都大 35。"""
        r, g, b = self.mean(box)
        return g > 105 and g > r + 35 and g > b + 35

    def orange(self, box):
        """橙色按钮（结束自动战斗等）：R 明显高于 G，G 高于 B。"""
        r, g, b = self.mean(box)
        return r > 150 and r > g + 30 and g > b + 25

    def pixels(self, box, rule):
        """按规则统计像素占比。rule(r, g, b) -> bool 数组。"""
        region = self.crop(box).astype(np.int16)
        r, g, b = region[..., 0], region[..., 1], region[..., 2]
        return float(rule(r, g, b).mean())

    def red_text(self, box, ratio=0.02):
        """红色文字（追踪栏里可点击的怪物名）。实测怪物名纯红 (194,0,0)。"""
        return self.pixels(box, lambda r, g, b: (r > 150) & (g < 110) & (b < 110)) >= ratio

    def blue_text(self, box, ratio=0.02):
        return self.pixels(box, lambda r, g, b: (b > 150) & (b > r + 45) & (b > g + 25)) >= ratio

    def yellow_text(self, box, ratio=0.02):
        return self.pixels(box, lambda r, g, b: (r > 170) & (g > 140) & (b < 110) & (r > b + 80)) >= ratio

    def green_text(self, box, ratio=0.02):
        return self.pixels(box, lambda r, g, b: (g > 140) & (g > r + 40) & (g > b + 40)) >= ratio

    def white_text(self, box, ratio=0.02):
        return self.pixels(box, lambda r, g, b: (r > 190) & (g > 190) & (b > 190)) >= ratio

    def red_rows(self, box, min_ratio=0.02, min_height=8, min_gap=3):
        """在 box 内找出红色文字所在的行，返回 [(y0, y1)]（全屏坐标）。

        追踪栏里红色怪物名就是可点击的寻路入口。
        """
        x0, y0, x1, y1 = _clip(box)
        region = self.crop((x0, y0, x1, y1)).astype(np.int16)
        r, g, b = region[..., 0], region[..., 1], region[..., 2]
        red = (r > 150) & (g < 110) & (b < 110)
        rows = red.sum(axis=1)
        width = max(1, x1 - x0)
        lines, start = [], None
        for y, count in enumerate(rows):
            if count / width >= min_ratio and start is None:
                start = y
            elif count / width < min_ratio and start is not None:
                if y - start >= min_height:
                    lines.append((y0 + start, y0 + y))
                start = None
        if start is not None and len(rows) - start >= min_height:
            lines.append((y0 + start, y0 + len(rows)))
        merged = []
        for line in lines:
            if merged and line[0] - merged[-1][1] <= min_gap:
                merged[-1] = (merged[-1][0], line[1])
            else:
                merged.append(line)
        return merged

    def red_extent(self, box):
        """红色文字在 box 内的横向范围 (x0, x1)，没有则 None。"""
        x0, y0, x1, y1 = _clip(box)
        region = self.crop((x0, y0, x1, y1)).astype(np.int16)
        r, g, b = region[..., 0], region[..., 1], region[..., 2]
        red = (r > 150) & (g < 110) & (b < 110)
        cols = np.where(red.sum(axis=0) > 0)[0]
        if len(cols) == 0:
            return None
        return (x0 + int(cols[0]), x0 + int(cols[-1]) + 1)

    def yellow_rows(self, box, min_ratio=0.03, min_height=8, min_gap=3):
        """在 box 内找出黄色文字所在的行，返回 [(y0, y1)]（全屏坐标）。

        对话框任务列表里的「交付」按钮、追踪栏里的 NPC 寻路链接都是黄字。
        """
        x0, y0, x1, y1 = _clip(box)
        region = self.crop((x0, y0, x1, y1)).astype(np.int16)
        r, g, b = region[..., 0], region[..., 1], region[..., 2]
        yellow = (r > 170) & (g > 130) & (b < 110)
        rows = yellow.sum(axis=1)
        width = max(1, x1 - x0)
        lines, start = [], None
        for y, count in enumerate(rows):
            if count / width >= min_ratio and start is None:
                start = y
            elif count / width < min_ratio and start is not None:
                if y - start >= min_height:
                    lines.append((y0 + start, y0 + y))
                start = None
        if start is not None and len(rows) - start >= min_height:
            lines.append((y0 + start, y0 + len(rows)))
        merged = []
        for line in lines:
            if merged and line[0] - merged[-1][1] <= min_gap:
                merged[-1] = (merged[-1][0], line[1])
            else:
                merged.append(line)
        return merged

    def yellow_extent(self, box):
        """黄色文字在 box 内的横向范围 (x0, x1)，没有则 None。"""
        x0, y0, x1, y1 = _clip(box)
        region = self.crop((x0, y0, x1, y1)).astype(np.int16)
        r, g, b = region[..., 0], region[..., 1], region[..., 2]
        yellow = (r > 170) & (g > 130) & (b < 110)
        cols = np.where(yellow.sum(axis=0) > 0)[0]
        if len(cols) == 0:
            return None
        return (x0 + int(cols[0]), x0 + int(cols[-1]) + 1)

    # ---------- 行分割 ----------
    def text_lines(self, box, min_height=8, min_gap=3, min_fill=2, thr=BRIGHT, rel=None):
        """按亮字掩码的横向投影切出文字行，返回 [(y0, y1)]（全屏坐标）。"""
        x0, y0, x1, y1 = _clip(box)
        region = self.mask_of((x0, y0, x1, y1), thr, rel=rel)
        rows = (region > 0).sum(axis=1)
        lines, start = [], None
        for y, count in enumerate(rows):
            if count >= min_fill and start is None:
                start = y
            elif count < min_fill and start is not None:
                if y - start >= min_height:
                    lines.append((y0 + start, y0 + y))
                start = None
        if start is not None and len(rows) - start >= min_height:
            lines.append((y0 + start, y0 + len(rows)))
        merged = []
        for line in lines:
            if merged and line[0] - merged[-1][1] <= min_gap:
                merged[-1] = (merged[-1][0], line[1])
            else:
                merged.append(line)
        return merged

    def line_tone(self, box, thr=BRIGHT):
        """判断一行文字的色调：'title'（蓝青色标题）或 'body'（灰白正文）。

        依据实测：任务名 B-G≈92，摘要 B-G≈17。
        """
        region = self.crop(box).astype(np.int16)
        bright = region.max(axis=2) > thr
        if bright.sum() < 20:
            return 'empty'
        r, g, b = (region[..., i][bright].mean() for i in range(3))
        return 'title' if (b - g) > 55 else 'body'

    def glyph_runs(self, box, min_width=4, min_gap=1, thr=BRIGHT, rel=None):
        """按纵向投影切出字块，返回 [(x0, x1)]（全屏坐标）。"""
        x0, y0, x1, y1 = _clip(box)
        region = self.mask_of((x0, y0, x1, y1), thr, rel=rel)
        cols = (region > 0).sum(axis=0)
        runs, start = [], None
        for x, count in enumerate(cols):
            if count > 0 and start is None:
                start = x
            elif count == 0 and start is not None:
                if x - start >= min_width:
                    runs.append((x0 + start, x0 + x))
                start = None
        if start is not None and len(cols) - start >= min_width:
            runs.append((x0 + start, x0 + len(cols)))
        if min_gap > 1:
            merged = []
            for run in runs:
                if merged and run[0] - merged[-1][1] < min_gap:
                    merged[-1] = (merged[-1][0], run[1])
                else:
                    merged.append(run)
            return merged
        return runs
