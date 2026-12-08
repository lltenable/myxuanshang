import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

man = json.loads(Path('runs/tracker-harvest/manifest.json').read_text(encoding='utf-8'))
items = [m for m in man if m['count'] >= 2]
pad, scale = 6, 3
rows = []
for m in items:
    with Image.open(f"runs/tracker-harvest/{m['name']}.png") as im:
        a = np.asarray(im.convert('L'))
    img = Image.fromarray(a).convert('L')
    img = img.resize((img.width*scale, img.height*scale), Image.NEAREST)
    canvas = Image.new('L', (max(i.width for i in [img]) + 300, img.height + pad*2), 255)
    canvas.paste(img, (150, pad))
    d = ImageDraw.Draw(canvas)
    d.text((4, 8), f"{m['name']} n={m['count']}", fill=0)
    rows.append(canvas)
W = max(r.width for r in rows); H = sum(r.height for r in rows)
out = Image.new('L', (W, H), 255)
y = 0
for r in rows:
    out.paste(r, (0, y)); y += r.height
out.save('runs/tracker-harvest-contact.png')
print('saved', out.size)
