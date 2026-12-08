from tracker_run import field_target

print('== 用例1：玉蜂林目标全完成，冰石雪原还有 pending ==')
rows = [
  dict(name='蝴蝶', objectives=[dict(status='done', monster='蝴蝶', scene='yufeng')]),
  dict(name='前往消灭', objectives=[dict(status='pending', monster='顽童冰妖', scene='bingshi')]),
]
t = field_target(rows, 'yufeng')
print('  选中:', t['name'], '->', t['scene'], '（期望 bingshi）')

print('== 用例2：两个场景都有 pending，人在玉蜂林 ==')
rows = [
  dict(name='蝴蝶', objectives=[dict(status='pending', monster='蝴蝶', scene='yufeng')]),
  dict(name='前往消灭', objectives=[dict(status='pending', monster='顽童冰妖', scene='bingshi')]),
]
t = field_target(rows, 'yufeng')
print('  选中:', t['name'], '->', t['scene'], '（期望先打 yufeng）')

print('== 用例3：场景没读出来，但怪物名已知 ==')
rows = [
  dict(name='老虎和雪兽', objectives=[dict(status='pending', monster='蓝怒雪兽', scene=None)]),
]
t = field_target(rows, 'yufeng')
print('  选中:', t['name'], '->', t['scene'], '（期望由怪物名补出 bingshi）')