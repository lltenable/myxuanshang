import json
from pathlib import Path
import ocr, tracker_reader as tr
from vision import Frame
man = json.loads(Path('runs/tracker-harvest/manifest.json').read_text(encoding='utf-8'))
cache = {}
for item in man:
    if item['count'] < 2: continue
    path = item['frame']
    if path not in cache:
        f = Frame(path)
        cache[path] = (f, ocr.read_lines(f, tr.TRACK))
    f, lines = cache[path]
    near = min(lines, key=lambda yt: abs(yt[0] - item['y'])) if lines else (0, '')
    print(f"{item['name']:8s} {item['w']}x{item['h']} n={item['count']:2d} y={item['y']:3d}  OCR={near[1]!r}")
