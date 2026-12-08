from pathlib import Path
import bounty, tracker_reader as reader, tracker_lib
from build_tracker_templates import TRACK
from vision import Frame
path = sorted(Path('runs/liveverify').rglob('*tracker.png'))[-1]
print('帧:', path.name)
f = Frame(path)
reds = [r for r in reader._rows(f) if r['red']]
print('红字行:', len(reds))
for row in reds:
    box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
    lib = tracker_lib.identify_box(f, box)
    legacy = reader._identify_monster(f, box, '')
    print(f"  y={row['y0']:3d}  库={lib}  实际调用={legacy}")
