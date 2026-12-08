import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
adb = lambda c: d.cmd(c).decode('utf-8','ignore').strip()

def shot(tag):
    f = d.screen(); Image.fromarray(f.rgb).save(f'runs/w-{tag}.png')
    return [t for y,t in ocr.read_lines(f,(0,780,900,900),scale=4) if t.strip()]

def clear():
    adb('shell am broadcast -a ADB_CLEAR_TEXT'); time.sleep(0.8)

# 重新点一次输入框确认焦点
d.tap(bounty.CHAT_INPUT_TAP); time.sleep(1.2)

print('=== A) input text 带 unicode 转义（Bash 引号形式）===')
clear(); print('清空后:', shot('a0'))
print(adb(r'shell input text "\u4f60\u597d\u4e16\u754c"'))
time.sleep(1.2)
print('输入区:', shot('a1'))

print('=== B) input text 直接中文 ===')
clear()
print(adb('shell input text 东玄城'))
time.sleep(1.2)
print('输入区:', shot('b1'))

print('=== C) ADBKeyboard base64 广播（脚本当前方案）===')
clear()
p = base64.b64encode('东玄城玉蜂林'.encode()).decode()
print(adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}'))
time.sleep(1.5)
print('输入区:', shot('c1'))
