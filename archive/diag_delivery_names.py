import bounty, ocr, tracker_reader as reader
d = bounty.Device(4)
f = d.screen()
rows = reader.scan(f)
print('追踪栏任务:', len(rows))
for r in rows:
    print(' ', r['name'], '| npc=', r['npc'], '| ready=', r['ready'], '| objs=', [(o.get('monster'), o.get('status'), o.get('progress')) for o in r['objectives']])
print('--- 追踪栏行 OCR ---')
for y, t in ocr.read_lines(f, bounty.TRACK):
    print(f'  {y:6.1f} {t!r}')
print('--- NPC 列表 OCR ---')
for y, t in ocr.read_lines(f, (600, 600, 1500, 880), scale=2):
    print(f'  {y:6.1f} {t!r}')
