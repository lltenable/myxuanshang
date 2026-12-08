import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())

# 收起键盘，回到正常聊天面板
d.back(); time.sleep(1.0)
f = d.screen()
print('chat_visible:', bounty.chat_visible(f), 'chat_tall:', bounty.chat_tall(f))
print('expand hit:', bounty.chat_expand_hit(f))

# 直接点输入框（此时面板在），输入链接
pt = bounty.CHAT_INPUT_TAP
print('点输入框', pt)
d.tap(pt)
time.sleep(1.2)
dump = d.cmd('shell dumpsys input_method').decode('utf-8','ignore')
for key in ('mInputShown','mCurMethodId'):
    for line in dump.splitlines():
        if key in line: print('  ', line.strip()[:120]); break

payload = base64.b64encode('[@MA|9|东玄城][@MA|10|精灵城]'.encode()).decode()
d.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {payload}')
time.sleep(1.2)
f2 = d.screen()
Image.fromarray(f2.rgb).save('runs/chat-input-after2.png')
lines = ocr.read_lines(f2, (0,770,900,900), scale=3)
print('输入行 OCR:', [(round(y),t) for y,t in lines if t.strip()])
# 找发送按钮
hit = f2.locate('chat-send', bounty.CHAT_SEND_BOX, thr=0.75)
print('发送按钮:', hit)
