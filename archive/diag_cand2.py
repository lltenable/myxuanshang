import json, os
import numpy as np, cv2
from pathlib import Path
from PIL import Image
man = json.loads(Path('runs/tracker-harvest/manifest.json').read_text(encoding='utf-8'))
known = {}
for name in sorted(x[:-4] for x in os.listdir('templates/tracker')):
    with Image.open(f'templates/tracker/{name}.png') as im:
        known[name] = np.asarray(im.convert('L'))
print('已知模板尺寸:', {k: v.shape for k, v in known.items()})
for item in man:
    if item['count'] < 2: continue
    with Image.open(f"runs/tracker-harvest/{item['name']}.png") as im:
        m = np.asarray(im.convert('L'))
    best = []
    for name, tpl in known.items():
        if tpl.shape[0] > m.shape[0] or tpl.shape[1] > m.shape[1]: continue
        r = cv2.matchTemplate(m.astype(np.float32), tpl.astype(np.float32), cv2.TM_CCOEFF_NORMED).max()
        best.append((round(float(r),3), name))
    best.sort(reverse=True)
    print(f"{item['name']:8s} {m.shape[1]}x{m.shape[0]} n={item['count']:2d} -> {best[:2]}")
