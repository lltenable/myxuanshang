from PIL import Image
import time
import bounty
d = bounty.Device(4)
dump = d.cmd('shell dumpsys input_method').decode('utf-8','ignore')
print('mInputShown:', [l.strip() for l in dump.splitlines() if 'mInputShown' in l][:2])
f = d.screen()
hit = bounty.chat_expand_hit(f)
print('chat_expand_hit:', hit)
print('chat_tall:', bounty.chat_tall(f))
if hit:
    print('gear point:', bounty.chat_button(f, 3))
# 先收集键盘，再点齿轮
d.back(); time.sleep(0.8)
f = d.screen()
print('按返回后 chat_visible:', bounty.chat_visible(f))
hit = bounty.chat_expand_hit(f)
if hit:
    pt = bounty.chat_button(f, 3)
    print('点齿轮', pt)
    d.tap(pt)
    for i in range(6):
        time.sleep(0.6)
        if bounty.chat_open(d.screen()):
            print('chat_open 成功，第', i+1, '次轮询')
            break
    else:
        print('chat_open 仍失败')
