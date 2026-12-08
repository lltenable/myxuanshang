"""撤掉误伤的完成态模板，改成按文字判「完成」。"""
import json
from pathlib import Path
from build_tracker_templates import OUT, TPL

idx = json.loads((TPL / 'index.json').read_text(encoding='utf-8'))
keep = []
removed = []
for item in idx:
    if item.get('role') == 'done-state':
        removed.append(item['file'])
        (OUT / item['file']).unlink(missing_ok=True)
    else:
        keep.append(item)
(TPL / 'index.json').write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding='utf-8')
print(f"移除完成态模板 {len(removed)}: {removed}")
print(f"剩余模板 {len(keep)}，已命名 {sum(1 for i in keep if i.get('name'))}")
