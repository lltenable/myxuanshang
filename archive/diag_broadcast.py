import time, base64, subprocess
from PIL import Image
import bounty, ocr
d = bounty.Device(4)

def adb(cmd):
    return d.cmd(cmd).decode('utf-8','ignore').strip()

print('当前 IME:', adb('shell settings get secure default_input_method'))
print('adbkeyboard 包:', 'com.android.adbkeyboard' in adb('shell pm list packages'))

# 焦点确认
dump = adb('shell dumpsys input_method')
for line in dump.splitlines():
    if 'mCurMethodId' in line or 'mInputShown' in line:
        print('  ', line.strip()[:120])

# 直接广播纯 ASCII 试探
print('--- 广播 ASCII ---')
print(adb('shell am broadcast -a ADB_INPUT_TEXT --es msg ABC123'))
time.sleep(1.5)
f = d.screen()
Image.fromarray(f.rgb).save('runs/chat-ascii.png')
lines = ocr.read_lines(f, (0,770,900,900), scale=4)
print('输入区:', [(round(y),t) for y,t in lines if t.strip()])

# 也试 base64
print('--- 广播 base64 中文 ---')
payload = base64.b64encode('东玄城'.encode()).decode()
print(adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg {payload}'))
time.sleep(1.5)
f = d.screen()
Image.fromarray(f.rgb).save('runs/chat-b64.png')
lines = ocr.read_lines(f, (0,770,900,900), scale=4)
print('输入区:', [(round(y),t) for y,t in lines if t.strip()])
