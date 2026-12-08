from PIL import Image
import bounty, ocr, tracker_reader as reader
d = bounty.Device(4)
f = d.screen()
Image.fromarray(f.rgb).save('runs/watch-track.png')
print('battle:', bounty.in_battle(f), 'rows:', len(bounty.tracker_rows(f)))
print('--- 追踪栏 OCR（原始）---')
for y, t in ocr.read_lines(f, bounty.TRACK):
    print(f'  {y:6.1f} {t!r}')
print('--- 解析结果 ---')
for r in reader.scan(f):
    print(' ', r['name'], [(o.get('status'), o.get('progress')) for o in r['objectives']], 'ready=', r['ready'])
