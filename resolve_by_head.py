"""用「任务名候选集合 - 已命名目标」的补集给剩余整块定名。

原理：一个任务块的任务名（大字，OCR 准）已经说清这单要打哪些怪；
      块内已命名的红字行把候选一个个排除，剩下的裁片只能是对应剩下的名字。
只接受唯一解；多解或零解一律留空，避免写错名字。
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import bounty
import ocr
import tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, TPL, pieces_of

ALIAS = {
    '九里弹蜂': ('九里弹蜂', '弹蜂'), '冒险雪鼠': ('冒险雪鼠', '雪鼠'),
    '顽童冰妖': ('顽童冰妖', '冰妖'), '蓝怒雪兽': ('蓝怒雪兽', '雪兽'),
    '獠牙之主': ('獠牙之主', '獠牙'), '仙人掌': ('仙人掌',),
    '光舞幻蝶': ('光舞幻蝶', '幻蝶'), '蝴蝶': ('蝴蝶',),
    '苍蝇老虎': ('苍蝇老虎', '蝇老虎', '苍老虎', '苍蝇', '老虎'),
    '麻布老虎': ('麻布老虎', '麻布', '老虎'), '巨峰神子': ('巨峰神子', '巨峰', '神子'),
    '伐木矮人': ('伐木矮人', '伐木', '矮人'), '伐木猿人': ('伐木猿人', '猿人'),
    '矮人工头': ('矮人工头', '人工头', '工头'), '蚀志鬼草': ('蚀志鬼草', '蚀志', '鬼草'),
    '愤怒之王': ('愤怒之王', '愤怒', '之王'), '冰凝结晶': ('冰凝结晶', '冰凝', '结晶'),
    '野猪牙': ('野猪牙',), '野猪肉': ('野猪肉',),
}
SCENE = dict(bounty.MONSTER_SCENE)


def chars_of(width: int) -> int:
    return min((2, 3, 4, 5), key=lambda n: abs(width - {2: 35, 3: 51, 4: 68, 5: 85}[n]))


def monsters_in_head(text: str) -> set[str]:
    clean = re.sub(r'[^\u4e00-\u9fa5]', '', text or '')
    return {name for name, als in ALIAS.items() if any(a and a in clean for a in als)}


def match_template(p: np.ndarray, ids, thr=0.90):
    h, w = p.shape
    best, sc = None, 0.0
    for tid, tpl in ids.items():
        if abs(tpl.shape[1] - w) > 8 or abs(tpl.shape[0] - h) > 3:
            continue
        s = cv2.resize(p.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
        r = float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
        if r > sc:
            best, sc = tid, r
    return (best if sc >= thr else None), sc


def main() -> int:
    ids = {}
    for png in sorted(OUT.glob('auto-*.png')):
        with Image.open(png) as im:
            ids[png.stem] = np.asarray(im.convert('L'))
    index = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    known = {i['file'][:-4]: i['name'] for i in index if i.get('name')}

    votes: dict[str, defaultdict] = defaultdict(lambda: defaultdict(int))
    for path in sorted(Path('runs').rglob('*.png')):
        try:
            frame = Frame(path)
        except Exception:
            continue
        rows = reader._rows(frame)
        lines = ocr.read_lines(frame, reader.TRACK)
        head, items = '', []
        def flush():
            if not items:
                return
            cands = monsters_in_head(head)
            if not cands:
                return
            named = {known[t] for t, _w in items if known.get(t)}
            open_ = [(t, w) for t, w in items if not known.get(t)]
            pool = {c for c in cands - named if True}
            for t, w in open_:
                pool_n = {c for c in pool if len(c) == chars_of(w)} or pool
                if len(pool_n) == 1:
                    votes[t][next(iter(pool_n))] += 1
        for row in rows:
            text = next((x for y, x in lines if abs(y - row['y0']) <= 4), '')
            if row['kind'] == 'head':
                flush()
                head, items = text, []
                continue
            if not row['red']:
                continue
            for p in pieces_of(frame, row):
                tid, sc = match_template(p, ids)
                if tid:
                    items.append((tid, int(p.shape[1])))
        flush()

    added = {}
    for tid, counter in votes.items():
        if tid in known:
            continue
        top = counter.most_common(2)
        if not top:
            continue
        (name, n) = top[0]
        only = len(top) < 2 or n >= 2 * top[1][1]
        if only and n >= 2:
            added[tid] = name
            print(f"{tid} -> {name}  (投票 {dict(counter)})")

    for item in index:
        tid = item['file'][:-4]
        if not item.get('name') and tid in added:
            item['name'] = added[tid]
            item['scene'] = SCENE.get(added[tid])
            with Image.open(OUT / item['file']) as im:
                im.save(TPL / f"{item['name']}.png")
    (TPL / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"新增命名 {len(added)} 个；总计 {sum(1 for i in index if i.get('name'))}/{len(index)}")
    for i in index:
        print(f"  {i['file']:14s} {i['w']}x{i['h']} n={i['count']:<3} -> {i.get('name')}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
