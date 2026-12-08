import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
adb = lambda c: d.cmd(c).decode('utf-8','ignore').strip()

def dump_focus(tag):
    dump = adb('shell dumpsys input_method')
    for k in ('mCurMethodId','mInputShown','mServedView','mCurFocusedWindow'):
        for line in dump.splitlines():
            if k in line:
                print(f'  [{tag}] {line.strip()[:130]}'); break
    else:
        pass

def read_box(tag):
    f = d.screen(); Image.fromarray(f.rgb).save(f'runs/z-{tag}.png')
    return [(round(y),t) for y,t in ocr.read_lines(f,(0,780,900,900),scale=4) if t.strip()]

print('=== 当前状态 ===')
dump_focus('init')
print('IME:', adb('shell settings get secure default_input_method'))

# 清空 + 点输入框
adb('shell am broadcast -a ADB_CLEAR_TEXT'); time.sleep(0.5)
d.tap(bounty.CHAT_INPUT_TAP); time.sleep(1.2)
dump_focus('after-tap')

print('=== 只发 ASCII：验证输入通道本身 ===')
print(adb('shell am broadcast -a ADB_INPUT_TEXT --es msg TEST123'))
time.sleep(1.5)
dump_focus('after-ascii')
print('输入区:', read_box('ascii'))
