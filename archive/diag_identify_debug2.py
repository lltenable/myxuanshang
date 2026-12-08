import sys, traceback
try:
    import bounty, tracker_reader as reader, tracker_lib
    from build_tracker_templates import TRACK
    d = bounty.Device(4)
    f = d.screen()
    print('battle=', bounty.in_battle(f), 'rows=', len(bounty.tracker_rows(f)), flush=True)
    reds = [r for r in reader._rows(f) if r['red']]
    print('红字行数=', len(reds), flush=True)
    for row in reds:
        box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
        pieces = tracker_lib.pieces_in_box(f, box)
        print('y=', row['y0'], 'pieces=', [p.shape for p in pieces], flush=True)
        for p in pieces:
            print('   ->', tracker_lib.identify(p), flush=True)
except Exception:
    traceback.print_exc()
