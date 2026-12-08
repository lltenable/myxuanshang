from PIL import Image
import bounty, ocr
d = bounty.Device(4)
f = d.screen()
Image.fromarray(f.rgb).save('runs/shop-now.png')
print('dlg:', bounty.dialog_detail_open(f))
print('pills:', bounty.deliver_pills(f))
print('board:', bounty.board_open(f), 'chat:', bounty.chat_visible(f))
print('--- 全屏 OCR ---')
for y, t in ocr.read_lines(f, (0, 0, 1600, 900), scale=2):
    if t.strip(): print(f'  {y:6.1f} {t!r}')
