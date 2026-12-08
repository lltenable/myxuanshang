import time
from PIL import Image
import bounty, ocr
d = bounty.Device(4)

def look(tag):
    f = d.screen()
    Image.fromarray(f.rgb).save(f'runs/login-{tag}.png')
    lines = [(round(y), t) for y, t in ocr.read_lines(f, (0, 620, 1600, 820), scale=2) if t.strip()]
    print(tag, '->', lines)
    return f

look('before')
for pt in ((650, 717), (700, 717), (750, 717), (600, 717)):
    print('点击', pt)
    d.tap(pt)
    time.sleep(2.0)
    f = look(f'after-{pt[0]}')
    if bounty.chat_visible(f) or bounty.tracker_rows(f):
        print('已回到游戏画面')
        break
