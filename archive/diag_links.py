import time
import bounty
d = bounty.Device(4)
d.back(); time.sleep(0.6)
f = d.screen()
print('chat_visible:', bounty.chat_visible(f), 'chat_tall:', bounty.chat_tall(f))
if bounty.chat_visible(f) and not bounty.chat_tall(f):
    try:
        f = bounty.chat_ensure_tall(d)
        print('已切长模式')
    except Exception as e:
        print('切长模式失败:', e)
f = d.screen()
print('--- 12 个链接命中情况 ---')
miss = []
for key in bounty.CHAT_LINKS:
    try:
        hit = bounty.chat_link_hit(f, key)
    except Exception as e:
        hit = None
    print(f'  {key:16s}', 'OK' if hit else 'MISSING')
    if not hit: miss.append(key)
print('缺失:', miss)
print('全部到位:', not miss)
