import time
import bounty
d = bounty.Device(4)
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())
f = d.screen()
print('chat_visible:', bounty.chat_visible(f), 'chat_tall:', bounty.chat_tall(f))
hit = bounty.chat_expand_hit(f)
print('expand hit:', hit)
# 1) 点输入框并看焦点
print('--- 点输入框 ---')
d.tap(bounty.CHAT_INPUT_TAP)
time.sleep(1.2)
dump = d.cmd('shell dumpsys input_method').decode('utf-8','ignore')
for key in ('mInputShown','mCurFocusedWindow','mServedView','mCurMethodId'):
    for line in dump.splitlines():
        if key in line:
            print('  ', line.strip()[:150]); break
# 2) 发一条测试文字，看是否上屏
print('--- 广播测试文字 ---')
import base64
payload = base64.b64encode('[@MA|9|东玄城]'.encode()).decode()
d.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {payload}')
time.sleep(1.0)
f2 = d.screen()
from PIL import Image
Image.fromarray(f2.rgb).crop((0, 780, 800, 900)).resize((1600, 240)).save('runs/chat-input-test.png')
import ocr
print('输入行 OCR:', ocr.read_lines(f2, (0,780,800,900), scale=3))
