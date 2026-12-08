import bounty, tracker_reader as reader, runlog
d = bounty.Device(4)
f = d.screen()
runlog.report_state(f)
rows = reader.scan(f)
print('可交付:', sum(1 for r in rows if r['ready']), '/', len(rows))
for r in rows:
    print(' ', r['name'], 'ready=', r['ready'], [(o.get('status'), o.get('progress')) for o in r['objectives']])
