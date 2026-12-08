import time
from PIL import Image
import bounty, ocr
d = bounty.Device(4)
f = d.screen()
crop = Image.fromarray(f.crop((0, 600, 900, 900)))
crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
words = ocr.ocr_words(crop)
for t, x, y, w, h in words:
    if any(k in t for k in ('强制', '登录', '确定', '返回')):
        px = x // 2
        py = 600 + y // 2
        cx = px + w // 4
        cy = py + h // 4
        print('词', repr(t), '中心=(', cx, ',', cy, ')')
