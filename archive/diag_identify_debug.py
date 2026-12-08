import time, traceback
import bounty, tracker_reader as reader, tracker_lib
from build_tracker_templates import TRACK
d = bounty.Device(4)
for i in range(30):
    f = d.screen()
    if not bounty.in_battle(f) and bounty.tracker_rows(f): break
    time.sleep(2)
for row in reader._rows(f):
    if not row['red']: continue
    box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
    pieces = tracker_lib.pieces_in_box(f, box)
    print('y=', row['y0'], 'box=', box, 'pieces=', [p.shape for p in pieces])
    for p in pieces:
        print('    identify ->', tracker_lib.identify(p))
    print('    identify_box ->', tracker_lib.identify_box(f, box))
    try:
        print('    _identify_monster ->', reader._identify_monster(f, box, ''))
    except Exception:
        traceback.print_exc()
