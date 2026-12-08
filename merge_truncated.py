"""把「被进度条截断的怪物名」并入主模板，并重建索引与字库。

实测依据（8 倍放大 OCR）：
    auto-11 与 苍蝇老虎 同块、OCR 读到「冖虍」「冖毖两」＝ 苍蝇被截断；
    auto-08 同块，OCR 读到「苍蝇」；
    auto-04 与 九里弹蜂 同块，OCR 读到「九里弹蜂」；
    auto-16 只剩「（0/15）」，怪物名不在行内，属于不可识别行，独立归类。
做法：给这些截断块登记「归属主名」，运行期匹配到它们时直接返回主名。
"""
from __future__ import annotations

import json
from pathlib import Path

import bounty
from build_tracker_templates import OUT, TPL

# 截断块 -> 归属主名（人工核对 8 倍 OCR 后确定）
TRUNCATED = {
    'auto-11': '苍蝇老虎',
    'auto-08': '苍蝇老虎',
    'auto-04': '九里弹蜂',
    'auto-21': None,   # 只剩（0/15），行内无怪物名
    'auto-16': None,
    'auto-27': None,
}

def main() -> int:
    index = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
    for item in index:
        tid = item['file'][:-4]
        if item.get('name'):
            item['alias_of'] = None
            item['role'] = 'primary'
            continue
        owner = TRUNCATED.get(tid)
        item['alias_of'] = owner
        item['role'] = 'truncated' if owner else 'progress-only'
        if owner:
            item['name'] = owner
            item['scene'] = bounty.MONSTER_SCENE.get(owner)
    (TPL / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    prim = [i for i in index if i['role'] == 'primary']
    trunc = [i for i in index if i['role'] == 'truncated']
    prog = [i for i in index if i['role'] == 'progress-only']
    print(f"主模板 {len(prim)}，截断归属 {len(trunc)}，纯进度行 {len(prog)}")
    for i in index:
        print(f"  {i['file']:14s} {i['w']}x{i['h']} n={i['count']:<3} name={i['name']} role={i['role']}")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
