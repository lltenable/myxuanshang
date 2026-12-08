import ocr, tracker_reader as tr
from vision import Frame
for name in ('0020-tracker.png','0035-tracker.png'):
    f = Frame('runs/liveverify/20261207-220841-998145/' + name)
    print('==', name)
    for row in tr._rows(f):
        if not row['red']: continue
        box = (tr.TRACK[0], row['y0']-2, tr.TRACK[2], row['y1']+2)
        for scale in (2,4,6):
            print('   scale', scale, ocr.read_lines(f, box, scale=scale))
