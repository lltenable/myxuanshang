"""任务栏怪物名识别库：用裁剪好的整块模板 + 索引，替代小字 OCR。

索引 sources：
    templates/tracker/index.json   每项含 file / name / scene / role
    runs/tracker-harvest/*.png     裁剪出来的红字掩码（与 index 的 file 同名字）
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / 'templates' / 'tracker' / 'index.json'
HARVEST = ROOT / 'runs' / 'tracker-harvest'

_cache: dict | None = None


def load(refresh: bool = False):
    """加载模板库。缺文件就跳过，不会抛异常。"""
    global _cache
    if _cache is not None and not refresh:
        return _cache
    items = []
    if INDEX.exists():
        for entry in json.loads(INDEX.read_text(encoding='utf-8')):
            name = entry.get('name')
            if not name:
                continue
            png = HARVEST / entry['file']
            if not png.exists():
                png = ROOT / 'templates' / 'tracker' / entry['file']
                if not png.exists():
                    continue
            with Image.open(png) as im:
                mask = np.asarray(im.convert('L'))
            items.append(dict(name=name, scene=entry.get('scene'), mask=mask,
                             w=int(entry.get('w') or mask.shape[1]), h=int(entry.get('h') or mask.shape[0]),
                             role=entry.get('role')))
    _cache = items
    return items


def pieces_in_box(frame, box):
    """把一个目标行区域切成若干红字裁片。

    必须与建库时用同一套掩码（r>70 且红通道明显高于 G/B）和同一套列簇切分，
    否则阈值不同会把字缘削掉，匹配分数直接掉下来。
    """
    from build_tracker_templates import red_mask, tight, word_runs
    mask = red_mask(frame, box)
    out = []
    for x0, x1 in word_runs(mask):
        piece = tight(mask[:, x0:x1 + 1])
        if piece is None:
            continue
        h, w = piece.shape
        if h >= 12 and w >= 30:
            out.append(piece)
    return out


def identify_box(frame, box, thr: float = 0.78):
    """整个行区域 -> (怪物名, 场景)。多块取分数最高、且名字明确的那个。

    实机阈值：2026-12-08 在 4 号实例上实测，同一批红字模板分数落在 0.79~0.82
    （离线回放是 0.92~0.99，实机渲染的抗锯齿会削掉字缘），原来 0.86 会把整栏判成
    认不出来、导致「有任务但以为没活」原地空转。0.78 仍保留 margin 判据防误认。
    """
    best = (None, None, 0.0)
    for piece in pieces_in_box(frame, box):
        name, scene, score = identify(piece, thr=thr)
        if name and score > best[2]:
            best = (name, scene, score)
        elif not name and score > best[2] and best[0] is None:
            best = (None, None, score)
    return best


def identify(piece: np.ndarray, thr: float = 0.78, margin: float = 0.05):
    """一块红字掩码 -> (怪物名, 场景, 分数)。认不出返回 (None, None, 0)。"""
    items = load()
    if piece is None or not items:
        return None, None, 0.0
    h, w = piece.shape
    scored = []
    for it in items:
        if abs(it['w'] - w) > 8 or abs(it['h'] - h) > 3:
            continue
        s = cv2.resize(piece.astype(np.float32), (it['w'], it['h']), interpolation=cv2.INTER_AREA)
        r = float(cv2.matchTemplate(s, it['mask'].astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
        scored.append((r, it['name'], it['scene']))
    if not scored:
        return None, None, 0.0
    scored.sort(reverse=True)
    best = scored[0]
    rivals = [s for s in scored[1:] if s[1] != best[1]]
    second = rivals[0][0] if rivals else 0.0
    if best[0] >= thr and (best[0] - second) >= margin:
        return best[1], best[2], best[0]
    return None, None, best[0]
