"""识别层回放自检：不连接模拟器、不产生任何输入，只用已采集的截图验证每一项识别。

用法：python selftest.py            # 全部用例
      python selftest.py -v         # 打印每项实际值
退出码 0 表示全部通过。
"""
import sys

import numpy as np

import bounty
import ocr
from vision import Frame, ROOT

VERBOSE = '-v' in sys.argv
RESULTS = []


def check(name, actual, expected):
    ok = actual == expected
    RESULTS.append((ok, name, actual, expected))
    if VERBOSE or not ok:
        print(f'{"PASS" if ok else "FAIL"}  {name}: 实际={actual} 期望={expected}')
    return ok


def check_true(name, actual):
    return check(name, bool(actual), True)


def frame(name):
    path = ROOT / 'probe' / f'{name}.png'
    return Frame(path if path.exists() else ROOT / f'{name}.png')


def section(title):
    print(f'\n—— {title} ——')


# ---------------------------------------------------------------- 面板与战斗状态
section('面板与战斗状态')
for name in ('live-3', 'live-4', 'live-5', 'live-6'):
    check(f'{name} 赏金榜已打开', bounty.board_open(frame(name)), True)
for name in ('live-0', 'live-11', 'live-12', 'live-13', 'live-14'):
    check(f'{name} 赏金榜未打开', bounty.board_open(frame(name)), False)

for name in ('live-0', 'live-11', 'live-14'):
    check(f'{name} 处于战斗中', bounty.in_battle(frame(name)), True)
for name in ('live-3', 'live-12', 'live-13'):
    check(f'{name} 不在战斗中', bounty.in_battle(frame(name)), False)

check('live-11 自动战斗面板（结束自动战斗）', bounty.auto_panel(frame('live-11')), True)
check('live-14 手动战斗无自动面板', bounty.auto_panel(frame('live-14')), False)
check('citymap-1 手动战斗有「自动」按钮',
      frame('citymap-1').ui('battle-auto-anchor', bounty.BATTLE_AUTO, 10), True)
check('live-11 自动战斗无「自动」按钮',
      frame('live-11').ui('battle-auto-anchor', bounty.BATTLE_AUTO, 10), False)

# ---------------------------------------------------------------- 榜单解析
section('赏金榜列表解析')
f4 = frame('live-4')
rows4 = bounty.board_rows(f4)
check('live-4 列表行数', len(rows4), 7)
expected4 = [(2, 0), (1, 0), (0, 2), (1, 0), (0, 1), (2, 0), (2, 0)]
actual4 = [bounty.row_kills(f4, (r[2], r[3])) for r in rows4]
check('live-4 每行(击败,捕捉)', actual4, expected4)

f3 = frame('bounty50-round3')
rows3 = bounty.board_rows(f3)
check('round3 列表行数', len(rows3), 6)
check('round3 每行(击败,捕捉)',
      [bounty.row_kills(f3, (r[2], r[3])) for r in rows3],
      [(0, 3), (0, 2), (0, 1), (1, 0), (1, 0), (0, 0)])

check('live-4 可接候选数（击败>0 且 捕捉=0）',
      sum(1 for k, c in actual4 if k > 0 and c == 0), 5)
check('round3 可接候选数',
      sum(1 for k, c in [(bounty.row_kills(f3, (r[2], r[3]))) for r in rows3] if k > 0 and c == 0), 2)

# ---------------------------------------------------------------- 详情核对
section('悬赏详情核对')
check('live-4 详情(击败,捕捉)', bounty.detail_kills(f4), (1, 0))
check('live-5 详情(击败,捕捉)', bounty.detail_kills(frame('live-5')), (0, 2))
check('live-6 详情(击败,捕捉)', bounty.detail_kills(frame('live-6')), (2, 0))
for name in ('live-4', 'live-5', 'live-6'):
    f = frame(name)
    check_true(f'{name} 接取按钮为绿色', f.green(bounty.ACCEPT_GREEN))
    check_true(f'{name} 接取按钮有「接取任务」文字',
               f.find('detail_jiequ', bounty.ACCEPT_TEXT, thr=0.7))
    check_true(f'{name} 能取出详情标题指纹', bounty.detail_title_mask(f) is not None)
check('live-3 未选中任务时无接取按钮', frame('live-3').green(bounty.ACCEPT_GREEN), False)

# 列表与详情的目标数必须一致，这是接单前的交叉校验
check('live-4 列表与详情目标数一致',
      bounty.row_kills(f4, (rows4[3][2], rows4[3][3]))[0] == bounty.detail_kills(f4)[0], True)
check('live-6 列表与详情目标数一致',
      bounty.row_kills(frame('live-6'), (bounty.board_rows(frame('live-6'))[5][2],
                                        bounty.board_rows(frame('live-6'))[5][3]))[0]
      == bounty.detail_kills(frame('live-6'))[0], True)

# ---------------------------------------------------------------- 任务身份指纹
section('任务身份指纹')
row = rows4[5]                                    # 捣乱的动物
list_mask = bounty.list_title_mask(f4, (row[0], row[1]))
check_true('能从列表取出任务名指纹', list_mask is not None)
for name in ('live-7', 'live-13', 'live-24'):
    hit = frame(name).find_mask(list_mask, bounty.TRACK_TITLE_BOX, rel=bounty.REL_TRACK, thr=0.55)
    check_true(f'{name} 追踪栏能定位本任务', hit)
    if hit:
        check(f'{name} 定位行号', hit[0].y, 236)

# 不同任务必须区分得开
other = bounty.list_title_mask(f4, (rows4[0][0], rows4[0][1]))   # 前往消除
hit_other = frame('live-7').find_mask(other, bounty.TRACK_TITLE_BOX, rel=bounty.REL_TRACK, thr=0.55)
check('追踪栏里没有「前往消除」', hit_other, [])

detail_mask = bounty.detail_title_mask(f4)          # 又是光舞幻蝶
check_true('能取出详情标题指纹', detail_mask is not None)
check('详情指纹在自身详情命中',
      len(f4.find_mask(detail_mask, bounty.DLG_HEAD, rel=bounty.REL_PANEL, thr=0.75)) > 0, True)
for name in ('live-5', 'live-6'):
    hit = frame(name).find_mask(detail_mask, bounty.DLG_HEAD, rel=bounty.REL_PANEL, thr=0.75)
    check(f'{name} 详情不误命中别的任务', hit, [])

# ---------------------------------------------------------------- 追踪栏结构
section('追踪栏结构')
for name in ('live-7', 'live-13', 'live-24'):
    rows = bounty.tracker_rows(frame(name))
    kinds = [r['kind'] for r in rows]
    check(f'{name} 追踪栏行类型', kinds, ['head', 'sub', 'sub', 'head', 'sub'])
    reds = [r for r in rows if frame(name).red_text(
        (bounty.TRACK[0], r['y0'], bounty.TRACK[2], r['y1']), ratio=0.02)]
    check(f'{name} 红色目标行数', len(reds), 2)

quest = dict(list_title=list_mask, detail_title=detail_mask)
found = bounty.quest_rows(frame('live-13'), quest)
check_true('quest_rows 能定位本任务', found is not None)
if found:
    reds, link, index = found
    # live-13 两个红色目标里有一个已经「完成」，必须被剔掉——否则会一直去传送打完了的怪
    check('live-13 本任务未完成目标数', len(reds), 1)
    check('live-13 本任务尚无寻路链接', link, None)
    # 剩下的那个是第 1 个目标（序号 0），go_to_target 靠它对回接单记下的怪物名顺序
    check('live-13 未完成目标是第几个', index, 0)

# ---------------------------------------------------------------- 击杀进度与完成标记
section('击杀进度与完成标记')
lines5 = ocr.read_lines(frame('now-5'), bounty.TRACK)
rows5t = bounty.tracker_rows(frame('now-5'))
red5 = [r for r in rows5t if frame('now-5').red_text(
    (bounty.TRACK[0], r['y0'], bounty.TRACK[2], r['y1']), 0.02)]
check('now-5 红色目标行数', len(red5), 4)
states5 = [bounty.target_state(frame('now-5'), r, lines5) for r in red5]
check('now-5 各目标是否完成', [s['done'] for s in states5], [True, False, False, True])
check('now-5 未完成目标进度', [(s['have'], s['need']) for s in states5 if not s['done']],
      [(0, 15), (12, 15)])
check('now-5 进度够但无完成标记时判完成',
      bounty.target_state(frame('now-5'), red5[2], lines5)['done'], False)
check('OCR 进度解析', ocr.parse_progress('·獠牙之主（0/15）'), (0, 15))
check('OCR 全角斜杠', ocr.parse_progress('冗里詳蜂，（12／15）'), (12, 15))
check('OCR 完成标记', ocr.is_done('丰（完成）'), True)

# ---------------------------------------------------------------- 怪物卡地图链接
section('怪物卡地图链接')
link8 = bounty.card_link(frame('live-8'), 277)     # 点击九里弹蜂那一行
check_true('live-8 找到绿色地图链接', link8 is not None)
if link8:
    check('live-8 链接纵向位置', 350 <= link8[1] <= 380, True)
link9 = bounty.card_link(frame('live-9'), 312)     # 点击冒险雪鼠那一行
check_true('live-9 找到绿色地图链接', link9 is not None)
if link9:
    check('live-9 链接纵向位置', 385 <= link9[1] <= 415, True)
check('live-4 榜单界面没有地图链接', bounty.card_link(f4, 277), None)
check('live-8 怪物卡已打开', bounty.card_open(frame('live-8')), True)
check('live-9 怪物卡已打开', bounty.card_open(frame('live-9')), True)
check('live-4 榜单界面未打开怪物卡', bounty.card_open(f4), False)

# ---------------------------------------------------------------- NPC 对话框
section('NPC 任务对话框')
f32, f33 = frame('live-32'), frame('live-33')
check('live-32 列表态未打开详情', bounty.dialog_detail_open(f32), False)
check('live-33 详情态已打开', bounty.dialog_detail_open(f33), True)
rows32 = bounty.dialog_list_rows(f32)
check('live-32 列表可操作行数', len(rows32), 1)
check_true('live-32 能识别「交付」按钮', f32.find('dlg_jiaofu_pill', (1280, 640, 1360, 720), thr=0.7))
check_true('live-33 交付按钮为绿色', f33.green(bounty.DLG_BTN_GREEN))
check_true('live-33 交付按钮有「交付」文字', f33.find('dlg_jiaofu_btn', bounty.DLG_BTN_BOX, thr=0.7))
check('live-33 放弃按钮不是绿色', f33.green((670, 660, 760, 690)), False)

# ---------------------------------------------------------------- 怪物名单与场景
section('怪物名单与场景')


def _monsters(f, row):
    return bounty.monsters_in(f, (bounty.BOARD_LIST[0], row[2] - 4, bounty.BOARD_LIST[2], row[3] + 4))


rows4m = bounty.board_rows(f4)
rows3m = bounty.board_rows(f3)
check('live-4 第4行怪物', _monsters(f4, rows4m[3]), ['光舞幻蝶'])
check('live-4 第4行场景', bounty.scene_of(_monsters(f4, rows4m[3]))[0], ['yufeng'])
check('live-4 第6行怪物', _monsters(f4, rows4m[5]), ['九里弹蜂', '冒险雪鼠'])
check('live-4 第6行场景', bounty.scene_of(_monsters(f4, rows4m[5]))[0], ['yufeng', 'bingshi'])
check('round3 第3行怪物（蚀志鬼草）', _monsters(f3, rows3m[2]), ['蚀志鬼草'])
check('round3 第3行场景', bounty.scene_of(_monsters(f3, rows3m[2]))[0], ['yunlu'])
check('round3 第1行场景', bounty.scene_of(_monsters(f3, rows3m[0]))[0], ['yufeng'])
check('怪物名单条目数', len(bounty.MONSTER_SCENE), 19)
check('名单外的怪物算未知', bounty.scene_of(['不存在的怪物']), ([], ['不存在的怪物']))

# now-5：补齐模板后的整榜识别
f5 = frame('now-5')
rows5 = bounty.board_rows(f5)
check('now-5 榜单行数', len(rows5), 7)
check('now-5 逐行怪物', [_monsters(f5, r) for r in rows5],
      [['麻布老虎', '蚀志鬼草'], ['野猪肉'], ['伐木矮人'], ['巨峰神子'],
       ['愤怒之王'], ['苍蝇老虎', '蓝怒雪兽'], ['九里弹蜂']])
check('now-5 逐行场景', [bounty.scene_of(_monsters(f5, r))[0] for r in rows5],
      [['yunlu'], ['bingshi'], ['yunlu'], ['yunlu'], ['bingshi'],
       ['yufeng', 'bingshi'], ['yufeng']])
# 共享前缀的模板不能互相误命中
check('伐木猿人 / 伐木矮人不重复命中', _monsters(f5, rows5[2]), ['伐木矮人'])

# ---------------------------------------------------------------- 怪物卡地图名
section('怪物卡地图名')
check('live-8 卡片地图名', bounty.card_map_scene(frame('live-8'), 277), 'yufeng')
check('live-9 卡片地图名', bounty.card_map_scene(frame('live-9'), 312), 'bingshi')
check('live-4 无卡片时认不出', bounty.card_map_scene(f4, 277), None)

# ---------------------------------------------------------------- 角色选择界面
section('角色选择界面')
check('fail-2 是角色选择界面', bounty.char_select_open(frame('fail-2')), True)
for name in ('now-1', 'now-3', 'live-4'):
    check(f'{name} 不是角色选择界面', bounty.char_select_open(frame(name)), False)

# ---------------------------------------------------------------- 汇总
passed = sum(1 for ok, *_ in RESULTS if ok)
total = len(RESULTS)
print(f'\n{"=" * 60}')
print(f'通过 {passed}/{total}')
if passed != total:
    print('失败项：')
    for ok, name, actual, expected in RESULTS:
        if not ok:
            print(f'  - {name}: 实际={actual} 期望={expected}')
    sys.exit(1)
print('识别层回放自检全部通过')
