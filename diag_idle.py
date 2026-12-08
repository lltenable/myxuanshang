from PIL import Image
import bounty, ocr
d = bounty.Device(4)
f = d.screen()
Image.fromarray(f.rgb).save('runs/idle-check.png')
print('battle:', bounty.in_battle(f), 'scene:', bounty.current_scene(f))
print('--- 画面文字 ---')
for y, t in ocr.read_lines(f, (0, 0, 1600, 900), scale=2):
    if t.strip(): print(f'  {y:6.1f} {t!r}')
