import time
import bounty, tracker_reader as reader
d = bounty.Device(4)
for i in range(30):
    f = d.screen()
    if not bounty.in_battle(f) and bounty.tracker_rows(f): break
    time.sleep(2)
print('--- 接入识别库后的解析结果 ---')
for r in reader.scan(f):
    print(' ', r['name'])
    for o in r['objectives']:
        print('     ', o.get('monster'), '| scene=', o.get('scene'), '| ', o.get('status'), o.get('progress'))
    print('     ready=', r['ready'])
