import time
from PIL import Image
import bounty, ocr, tracker_reader as reader
d = bounty.Device(4)
for i in range(40):
    f = d.screen()
    if not bounty.in_battle(f) and bounty.tracker_rows(f):
        print('非战斗帧，第', i + 1, '次轮询')
        Image.fromarray(f.rgb).save('runs/watch-track2.png')
        for y, t in ocr.read_lines(f, bounty.TRACK):
            print(f'  {y:6.1f} {t!r}')
        print('--- 解析 ---')
        for r in reader.scan(f):
            print(' ', r['name'], [(o.get('status'), o.get('progress')) for o in r['objectives']])
        break
    time.sleep(2)
else:
    print('40 次内没抓到非战斗帧')
