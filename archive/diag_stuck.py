from PIL import Image
import bounty, ocr
d = bounty.Device(4)
f = d.screen()
Image.fromarray(f.rgb).save('runs/stuck.png')
for name, fn in (('board', bounty.board_open), ('battle', bounty.in_battle), ('chat_visible', bounty.chat_visible), ('chat_open', bounty.chat_open), ('dlg', bounty.dialog_detail_open), ('map', bounty.map_open), ('char_select', bounty.char_select_open)):
    try: print(name, '=', fn(f))
    except Exception as e: print(name, 'ERR', e)
print('--- 画面文字 ---')
for y, t in ocr.read_lines(f, (0, 0, 1600, 900), scale=2):
    if t.strip(): print(f'  {y:6.1f} {t!r}')
