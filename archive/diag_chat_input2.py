import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)

print('=== 修复前 ===')
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())

print('=== 调用自愈 ===')
print('切换:', bounty.ensure_adb_ime(d))
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())

f = d.screen()
print('chat_tall:', bounty.chat_tall(f))
if not bounty.chat_tall(f):
    bounty.chat_ensure_tall(d)

d.tap(bounty.CHAT_INPUT_TAP)
time.sleep(1.0)
dump = d.cmd('shell dumpsys input_method').decode('utf-8','ignore')
for key in ('mInputShown','mCurMethodId'):
    for line in dump.splitlines():
        if key in line:
            print('  ', line.strip()[:120]); break

payload = base64.b64encode('[@MA|9|东玄城][@MA|10|精灵城]'.encode()).decode()
d.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {payload}')
time.sleep(1.2)
f2 = d.screen()
Image.fromarray(f2.rgb).save('runs/chat-input-after.png')
print('输入行 OCR:', ocr.read_lines(f2, (0,780,800,900), scale=3))
print('清空测试输入')
d.cmd('shell am broadcast -a ADB_CLEAR_TEXT')
