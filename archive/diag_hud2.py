import bounty, ocr, json, numpy as np
from PIL import Image
f = bounty.Frame(r'runs\\diag-hud.png')
print('in_battle', bounty.in_battle(f))
print('board_open', bounty.board_open(f))
print('chat_visible', bounty.chat_visible(f))
print('char_select', bounty.char_select_open(f))
print('--- 全屏 OCR ---')
for y,t in ocr.read_lines(f, (0,0,1600,900)):
    if t.strip(): print(y, t)
print('--- 亮度分区 ---')
for box in [(0,0,1600,120),(1280,0,1600,60),(1300,0,1600,45),(1340,2,1530,40)]:
    print(box, 'mean', round(float(f.mean(box)),1), 'max', int(f.crop(box).max()))
