import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())
print('包版本:', d.cmd('shell dumpsys package com.android.adbkeyboard').decode('utf-8','ignore').split('versionName=')[1][:12] if 'versionName=' in d.cmd('shell dumpsys package com.android.adbkeyboard').decode('utf-8','ignore') else '?')
print('--- 广播 ASCII 测试 ---')
print(d.cmd('shell am broadcast -a ADB_INPUT_TEXT --es msg HELLO').decode().strip())
time.sleep(1.2)
f = d.screen()
Image.fromarray(f.rgb).save('runs/ime-test1.png')
print('输入区:', [(round(y),t) for y,t in ocr.read_lines(f, (0,770,900,900), scale=4) if t.strip()])
print('--- 广播 base64 中文 ---')
p = base64.b64encode('东玄城'.encode()).decode()
print(d.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}').decode().strip())
time.sleep(1.2)
f = d.screen()
Image.fromarray(f.rgb).save('runs/ime-test2.png')
print('输入区:', [(round(y),t) for y,t in ocr.read_lines(f, (0,770,900,900), scale=4) if t.strip()])
