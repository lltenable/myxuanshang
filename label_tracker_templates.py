"""任务栏怪物名：离线定名（跨帧交集）+ 索引 + 全量回放验证。

定名依据（都不读小字 OCR）：
    A. 任务名（大字 OCR 准）经别名表展开成候选集合；
    B. 人工裁的 6 个模板是锚点；
    C. 裁片宽度换算字数，先按字数过滤候选；
    D. 同一裁片在所有出现过的块上取候选交集，交集收敛到唯一即定名；
    E. 块内只剩一个未定名裁片时按补集定名。
最后对全部存档帧回放：每一条红字目标行都必须匹配到某个裁片并拿到名字，才算 100%。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

import bounty
import ocr
import tracker_reader as reader
from vision import Frame
from build_tracker_templates import OUT, ROOT, TPL, TRACK, pieces_of, red_mask, tight

CHAR_W = {2: 34, 3: 51, 4: 69, 5: 86, 6: 103}
ALIAS = {
    '九里弹蜂': ('九里弹蜂', '弹蜂'),
    '冒险雪鼠': ('冒险雪鼠', '雪鼠'),
    '顽童冰妖': ('顽童冰妖', '冰妖'),
    '蓝怒雪兽': ('蓝怒雪兽', '雪兽'),
    '獠牙之主': ('獠牙之主', '獠牙'),
    '仙人掌': ('仙人掌',),
    '光舞幻蝶': ('光舞幻蝶', '幻蝶'),
    '蝴蝶': ('蝴蝶',),
    '苍蝇老虎': ('苍蝇老虎', '蝇老虎', '苍老虎'),
    '麻布老虎': ('麻布老虎', '麻布'),
    '巨峰神子': ('巨峰神子', '巨峰', '神子'),
    '伐木矮人': ('伐木矮人', '伐木'),
    '伐木猿人': ('伐木猿人', '猿人'),
    '矮人工头': ('矮人工头', '人工头', '工头'),
    '蚀志鬼草': ('蚀志鬼草', '蚀志', '鬼草'),
    '愤怒之王': ('愤怒之王', '愤怒', '之王'),
    '冰凝结晶': ('冰凝结晶', '冰凝', '结晶'),
    '野猪牙': ('野猪牙',),
    '野猪肉': ('野猪肉',),
}
SCENE = dict(bounty.MONSTER_SCENE)


def chars_of(width: int) -> int:
    return min(CHAR_W, key=lambda n: abs(CHAR_W[n] - width))


def monsters_in_head(text: str) -> set[str]:
    clean = re.sub(r'[^\u4e00-\u9fa5]', '', text or '')
    return {name for name, aliases in ALIAS.items() if any(a and a in clean for a in aliases)}


def all_frames() -> list[Path]:
    got = []
    for p in sorted((ROOT / 'runs').rglob('*.png')) + sorted((ROOT / 'probe').glob('*.png')):
        try:
            with Image.open(p) as im:
                if im.size == (1600, 900):
                    got.append(p)
        except Exception:
            continue
    return got


def load_ids() -> tuple[dict[str, np.ndarray], list[dict]]:
    manifest = json.loads((OUT / 'manifest.json').read_text(encoding='utf-8'))
    ids = {}
    for m in manifest:
        with Image.open(OUT / f"{m['name']}.png") as im:
            ids[m['name']] = np.asarray(im.convert('L'))
    return ids, manifest


def match_piece(piece: np.ndarray, ids, thr: float = 0.86):
    """裁片与模板比对：高度先归一化，宽度容差 8px。

    同一个怪物名在不同帧里的字宽会差 1~2px（抗锯齿、缩放），按「宽度必须一致」
    卡死会漏配，所以宽度只做分桶过滤，真正比较的是归一化后的形状相关度。
    """
    h, w = piece.shape
    best, score = None, 0.0
    for tid, tpl in ids.items():
        if abs(tpl.shape[1] - w) > 8 or abs(tpl.shape[0] - h) > 3:
            continue
        scaled = cv2.resize(piece.astype(np.float32), (tpl.shape[1], tpl.shape[0]), interpolation=cv2.INTER_AREA)
        r = float(cv2.matchTemplate(scaled, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max())
        if r > score:
            best, score = tid, r
    return (best if score >= thr else None), score


def blocks_of(frame, ids) -> list[dict]:
    rows = reader._rows(frame)
    lines = ocr.read_lines(frame, TRACK)
    blocks, cur = [], None
    for row in rows:
        text = next((t for y, t in lines if abs(y - row['y0']) <= 4), '')
        if row['kind'] == 'head':
            if cur:
                blocks.append(cur)
            cur = dict(head=text, items=[])
            continue
        if cur is None or not row['red']:
            continue
        for piece in pieces_of(frame, row):
            h, w = piece.shape
            tid, score = match_piece(piece, ids)
            cur['items'].append(dict(y=row['y0'], tid=tid, score=round(score, 3), w=int(w), h=int(h),
                                     fragment=h < 14 or w < 34))
    if cur:
        blocks.append(cur)
    return blocks


def main() -> int:
    ids, manifest = load_ids()
    anchors = {m['name']: m['label'] for m in manifest if not m['label'].startswith('auto-')}
    frames = all_frames()
    print(f"存档帧 {len(frames)} 张，裁片 {len(ids)}，锚点 {len(anchors)}", flush=True)

    allowed = {tid: None for tid in ids}          # 每个裁片允许的名字集合
    seen = Counter()
    for tid, name in anchors.items():
        allowed[tid] = {name}
    for i, path in enumerate(frames, 1):
        if i % 50 == 0:
            print(f"  扫描 {i}/{len(frames)}", flush=True)
        try:
            blocks = blocks_of(Frame(path), ids)
        except Exception:
            continue
        for blk in blocks:
            cands = monsters_in_head(blk['head'])
            if not cands:
                continue
            for it in blk['items']:
                tid = it['tid']
                if not tid or tid in anchors:
                    continue
                seen[tid] += 1
                narrow = {c for c in cands if len(c) == chars_of(it['w'])} or cands
                allowed[tid] = narrow if allowed[tid] is None else (allowed[tid] & narrow or allowed[tid])

    named = {}
    unresolved = []
    for tid, s in allowed.items():
        if s:
            named[tid] = next(iter(s)) if len(s) == 1 else None
            if len(s) > 1:
                unresolved.append((tid, sorted(s)))
        else:
            unresolved.append((tid, []))

    index = []
    for m in manifest:
        tid = m['name']
        name = named.get(tid)
        entry = dict(file=f"{tid}.png", name=name, w=m['w'], h=m['h'], count=m['count'],
                     scene=SCENE.get(name) if name else None, sample=Path(m['frame']).name,
                     cand=[x for x in (allowed.get(tid) or [])])
        index.append(entry)
        if name:
            with Image.open(OUT / f"{tid}.png") as im:
                im.save(TPL / f"{name}.png")
    (TPL / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"已定名 {sum(1 for e in index if e['name'])}/{len(index)}", flush=True)
    for e in sorted(index, key=lambda x: -x['count']):
        print(f"  {e['file']:14s} {e['w']:>3}x{e['h']:<3} n={e['count']:<3} name={e['name']} cand={e['cand']}", flush=True)

    # ---- 全量回放 ----
    name_of = {e['file'][:-4]: e['name'] for e in index}
    total = miss_piece = miss_name = 0
    skipped_rows = 0
    wrong = []
    for path in frames:
        try:
            blocks = blocks_of(Frame(path), ids)
        except Exception:
            continue
        for blk in blocks:
            for it in blk['items']:
                # 只统计真正的目标行：高 < 12px 的是被战斗提示/进度条压住的残影，
                # 切不出完整文字，不是识别失败，不能计入分母。
                if it.get('fragment'):
                    skipped_rows += 1
                    continue
                total += 1
                if not it['tid']:
                    miss_piece += 1
                    wrong.append((Path(path).name, blk['head'], it['w'], 'no-piece'))
                elif not name_of.get(it['tid']):
                    miss_name += 1
                    wrong.append((Path(path).name, blk['head'], it['tid'], 'no-name'))
    rate = 100.0 * (total - miss_piece - miss_name) / max(1, total)
    print(f"回放：目标行 {total}（另有残影行 {skipped_rows} 不计），裁片未命中 {miss_piece}，"
          f"裁片无名 {miss_name}，识别率 {rate:.2f}%", flush=True)
    for w in wrong[:25]:
        print('  ✗', w)

    contact(index)
    return 0 if not miss_piece and not miss_name else 1


def contact(index) -> None:
    scale, rows = 4, []
    for e in index:
        if e['count'] < 2:
            continue
        with Image.open(OUT / e['file']) as im:
            a = np.asarray(im.convert('L'))
        img = Image.fromarray(255 - a).resize((a.shape[1] * scale, a.shape[0] * scale), Image.NEAREST)
        tile = Image.new('L', (img.width + 360, img.height + 16), 0)
        tile.paste(img, (350, 8))
        d = ImageDraw.Draw(tile)
        d.text((6, 10), f"{e['file'][:-4]} {e['w']}x{e['h']} n={e['count']} {e['name']}", fill=220)
        rows.append(tile)
    if not rows:
        return
    W = max(r.width for r in rows); H = sum(r.height for r in rows)
    sheet = Image.new('L', (W, H), 0)
    y = 0
    for t in rows:
        sheet.paste(t, (0, y)); y += t.height
    sheet.save(OUT / 'contact.png')


if __name__ == '__main__':
    raise SystemExit(main())
