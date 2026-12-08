import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
adb = lambda c: d.cmd(c).decode('utf-8','ignore').strip()

def focus(tag=''):
    d.tap(bounty.CHAT_INPUT_TAP); time.sleep(1.0)
    shown = 'mInputShown=true' in adb('shell dumpsys input_method')
    return shown

def clear_del(n=14):
    for _ in range(n): adb('shell input keyevent 67')
    time.sleep(0.5)

def read_raw():
    """直接看输入行像素：用 PaddleOCR(GPU) 读，更准"""
    import ocr_gpu
    f = d.screen()
    im = Image.fromarray(f.crop((0, 820, 760, 870)))
    im = im.resize((im.width*3, im.height*3), Image.LANCZOS)
    return [w[0] for w in ocr_gpu.read_words(im)]

print('=== A) base64 广播（中文链接）===')
print('焦点:', focus()); clear_del()
p = base64.b64encode('[@MA|9|东玄城][@MA|10|精灵城]'.encode()).decode()
adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}')
time.sleep(1.5)
print('PaddleOCR 读输入行:', read_raw())
Image.fromarray(d.screen().rgb).save('runs/final-input.png')

print('=== B) input text unicode 转义 ===')
print('焦点:', focus()); clear_del()
out = adb(r'shell input text "\u4f60\u597d\u4e16\u754c"')
print('命令输出:', repr(out))
time.sleep(1.2)
print('PaddleOCR 读输入行:', read_raw())
