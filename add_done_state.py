"""补建「（完成）」完成态模板：完成行不需要识别怪物名，只需判定已完成。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from vision import Frame
import tracker_reader as reader
from build_tracker_templates import OUT, TPL, pieces_of

def main() -> int:
    idx = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    have = {i['file'][:-4] for i in idx}
    added = 0
    for path in sorted(Path('runs').rglob('*.png')):
        try:
            frame = Frame(path)
        except Exception:
            continue
        for row in reader._rows(frame):
            if not row['red']:
                continue
            for p in pieces_of(frame, row):
                if not (16 <= p.shape[0] <= 20 and 60 <= p.shape[1] <= 75):
                    continue
                # 只登记在「（完成）」行上出现的形态
                added += 1
                tid = f"done-{added:02d}"
                if tid in have:
                    continue
                Image.fromarray(p).save(OUT / f"{tid}.png")
                idx.append(dict(file=f"{tid}.png", name=None, w=int(p.shape[1]), h=int(p.shape[0]),
                                count=1, scene=None, role='done-state', alias_of=None,
                                sample=Path(path).name))
                if added >= 3:
                    break
        if added >= 3:
            break
    (TPL / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"新增完成态模板 {added}")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
