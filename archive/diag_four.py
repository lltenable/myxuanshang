import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
adb = lambda c: d.cmd(c).decode('utf-8','ignore').strip()

def read_input():
    f = d.screen()
    return [t for y,t in ocr.read_lines(f,(0,775,900,895),scale=4) if t.strip()]

def focus():
    d.tap(bounty.CHAT_INPUT_TAP); time.sleep(1.0)
    dump = adb('shell dumpsys input_method')
    shown = 'mInputShown=true' in dump
    method = next((l.strip() for l in dump.splitlines() if 'mCurMethodId' in l), '')
    print('   焦点:', 'shown' if shown else 'HIDDEN', '|', method[:60])
    return shown

def clear_del(n=12):
    for _ in range(n):
        adb('shell input keyevent 67')
    time.sleep(0.6)

def test(label, fn):
    print('===', label)
    focus()
    clear_del()
    print('   清空后:', read_input())
    fn()
    time.sleep(1.4)
    print('   输入后:', read_input())

def send_b64(text):
    p = base64.b64encode(text.encode()).decode()
    print('   ', adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}').splitlines()[-1])

test('A) base64 广播（中文）', lambda: send_b64('东玄城玉蜂林'))
test('B) input text 转义', lambda: print('   ', adb(r'shell input text "\u4f60\u597d"')))
test('C) input text 直写中文', lambda: print('   ', adb('shell input text 测试')))
test('D) base64 广播（纯 ASCII 对照）', lambda: send_b64('ABC789'))
