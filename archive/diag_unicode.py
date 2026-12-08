import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
adb = lambda c: d.cmd(c).decode('utf-8','ignore').strip()

def clear():
    adb('shell am broadcast -a ADB_CLEAR_TEXT'); time.sleep(0.8)
def read_box(tag):
    f = d.screen(); Image.fromarray(f.rgb).save(f'runs/u-{tag}.png')
    return [(round(y),t) for y,t in ocr.read_lines(f,(0,790,900,880),scale=4) if t.strip()]

# 确保焦点
d.back(); time.sleep(0.6)
f = d.screen()
if bounty.chat_visible(f) and not bounty.chat_tall(f): bounty.chat_ensure_tall(d)
d.tap(bounty.CHAT_INPUT_TAP); time.sleep(1.0)

print('=== A) input text 带 \\u 转义 ===')
clear()
print(adb(r'shell input text "\u4f60\u597d"'))
time.sleep(1.0)
print('输入区:', read_box('esc'))

print('=== B) input text 直接写中文 ===')
clear()
print(adb('shell input text 你好'))
time.sleep(1.0)
print('输入区:', read_box('cn'))

print('=== C) ADBKeyboard base64 广播 ===')
clear()
p = base64.b64encode('东玄城玉蜂林'.encode()).decode()
print(adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}'))
time.sleep(1.2)
print('输入区:', read_box('b64'))
