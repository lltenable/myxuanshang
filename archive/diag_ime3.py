import time, base64
import bounty, ocr
from PIL import Image
d = bounty.Device(4)
print('IME:', d.cmd('shell settings get secure default_input_method').decode().strip())

# 收起键盘并确保面板
d.back(); time.sleep(0.8)
f = d.screen()
if bounty.chat_visible(f) and not bounty.chat_tall(f):
    f = bounty.chat_ensure_tall(d)

# 点输入框
d.tap(bounty.CHAT_INPUT_TAP)
time.sleep(1.2)
dump = d.cmd('shell dumpsys input_method').decode('utf-8','ignore')
for k in ('mCurMethodId','mInputShown'):
    for line in dump.splitlines():
        if k in line: print('  ', line.strip()[:120]); break

print('--- 广播 ASCII ---')
print(d.cmd('shell am broadcast -a ADB_INPUT_TEXT --es msg ABC').decode().strip())
time.sleep(1.2)
f = d.screen(); Image.fromarray(f.rgb).save('runs/t1.png')
print('输入区:', [(round(y),t) for y,t in ocr.read_lines(f,(0,790,900,880),scale=4) if t.strip()])

print('--- 广播中文 base64 ---')
p = base64.b64encode('[@MA|9|东玄城]'.encode()).decode()
print(d.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {p}').decode().strip())
time.sleep(1.5)
f = d.screen(); Image.fromarray(f.rgb).save('runs/t2.png')
print('输入区:', [(round(y),t) for y,t in ocr.read_lines(f,(0,790,900,880),scale=4) if t.strip()])
