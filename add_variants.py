"""把「同名的低分变体」补进模板库，做最后一轮收口。

观察：剩余未解行与某个已命名模板的分数稳定在 0.77~0.88，第二名远低；
它们不是别的怪物，而是同一名字在字位漂移/抗锯齿差异下的另一种渲染。
做法：分数 >= 0.78 且领先不同名的第二名 >= 0.10 时，把该帧裁片存成新的变体模板，
      归到同一个名字下；索引里用 variants 记录，不改主模板。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import bounty
from vision import Frame
import tracker_reader as reader
from build_tracker_templates import OUT, TPL, pieces_of

CHAR_W = 17.3


def main() -> int:
    idx = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    ids, name_of = {}, {}
    for item in idx:
        tid = item['file'][:-4]
        with Image.open(OUT / item['file']) as im:
            ids[tid] = np.asarray(im.convert('L'))
        name_of[tid] = item.get('name')

    added = []
    seq = 0
    for path in sorted(Path('runs').rglob('*.png')):
        try:
            frame = Frame(path)
        except Exception:
            continue
        for row in reader._rows(frame):
            if not row['red']:
                continue
            for p in pieces_of(frame, row):
                if p.shape[0] < 14:
                    continue
                h, w = p.shape
                scored = []
                for tid, tpl in ids.items():
                    if abs(tpl.shape[1] - w) > 8 or abs(tpl.shape[0] - h) > 3:
                        continue
                    s = cv2.resize(p.astype(np.float32), (tpl.shape[1], tpl.shape[0]),
                                   interpolation=cv2.INTER_AREA)
                    scored.append((float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max()), tid))
                if not scored:
                    continue
                scored.sort(reverse=True)
                best_score, best = scored[0]
                if not (0.78 <= best_score < 0.90) or not name_of.get(best):
                    continue
                own = name_of[best]
                rivals = [s for s, t in scored[1:] if name_of.get(t) != own]
                if rivals and (best_score - rivals[0]) < 0.10:
                    continue
                # 与已有同名变体重复就不存
                dup = False
                for tid, tpl in ids.items():
                    if name_of.get(tid) != own or tpl.shape != p.shape:
                        continue
                    s = cv2.resize(p.astype(np.float32), (tpl.shape[1], tpl.shape[0]),
                                   interpolation=cv2.INTER_AREA)
                    if float(cv2.matchTemplate(s, tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max()) > 0.95:
                        dup = True
                        break
                if dup:
                    continue
                seq += 1
                tid = f"var-{seq:02d}"
                Image.fromarray(p).save(OUT / f"{tid}.png")
                ids[tid] = p
                name_of[tid] = own
                idx.append(dict(file=f"{tid}.png", name=own, w=int(w), h=int(h), count=1,
                                scene=bounty.MONSTER_SCENE.get(own), role='variant', alias_of=own,
                                sample=Path(path).name))
                added.append((tid, own, round(best_score, 3)))
    (TPL / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"新增变体 {len(added)} 个")
    for a in added:
        print('  ', a)
    print(f"模板总数 {len(idx)}，已命名 {sum(1 for i in idx if i.get('name'))}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
