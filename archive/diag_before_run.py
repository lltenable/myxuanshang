import bounty, tracker_reader as reader, runlog
d = bounty.Device(4)
f = d.screen()
runlog.report_state(f)
print('dlg:', bounty.dialog_detail_open(f), 'pills:', len(bounty.deliver_pills(f)), 'board:', bounty.board_open(f))
rows = reader.scan(f)
print('任务数:', len(rows))
for r in rows:
    print('  ', r['name'], '| ready=', r['ready'], '| objs=', [(o.get('status'), o.get('progress')) for o in r['objectives']])
