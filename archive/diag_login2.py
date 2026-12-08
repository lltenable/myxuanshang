from PIL import Image
import bounty, ocr
d = bounty.Device(4)
f = d.screen()
im = Image.fromarray(f.rgb)
words = ocr.ocr_words(im)
print('词数:', len(words))
for t, x, y, w, h in words:
    if any(k in t for k in ('强制', '登录', '确定', '返回', '账号')):
        print(repr(t), x, y, w, h, '-> center', x + w // 2, y + h // 2)
