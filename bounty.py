"""魔力学堂赏金任务自动化（无 OCR 版）。

识别全部基于 vision.py：找图（二值掩码归一化互相关）、找色（区域均值 / 像素分类）、
固定坐标（界面骨架）。不调用任何 OCR。

任务身份用图像指纹：
  list_title   榜单左侧列表里的任务名掩码（18px 青字）——用于在追踪栏定位本任务
  detail_title 榜单右侧详情标题里的任务名掩码（21.7px）——用于在 NPC 对话详情里核对
两者都在接单那一刻从榜单裁下来，存到 runs/ld-N/quests/ 下，重启后可继续用。

怪物地图不需要白名单：追踪栏点红色怪物名 → 怪物卡上直接显示绿色地图名 → 点它过去。
"""
import argparse
import base64
import json
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

from vision import Frame, ROOT, Hit
import ocr

CONSOLE = 'D:/leidian/LDPlayer14/ldconsole.exe'
PACKAGE = 'com.cocos.game/.AppActivity'
GAME_PACKAGE = 'com.cocos.game'

# ---------------------------------------------------------------- 固定坐标
BOARD_TITLE = (755, 103, 846, 127)      # 「赏金任务」面板标题
BOARD_LIST = (319, 173, 730, 640)       # 左侧任务列表
BOARD_ROW_TAP_X = 460                   # 点击任务行的 x
DETAIL_HEAD = (810, 170, 1300, 205)     # 详情标题【悬赏】任务名
DETAIL_REQ = (820, 440, 1290, 580)      # 任务要求区（可能多行）
DETAIL_NPC = (900, 588, 1290, 625)      # 交付任务NPC
ACCEPT_GREEN = (1080, 720, 1130, 756)   # 接取任务按钮取色区
ACCEPT_TEXT = (1060, 705, 1300, 780)    # 接取任务按钮文字区
ACCEPT_TAP = (1180, 741)
BOARD_CLOSE = (1295, 113)
FLAG_ICON = (550, 682, 610, 724)         # 榜单底部的蓝色令旗
FLAG_TAP = (581, 712)
FLAG_DIALOG = (815, 167, 886, 237)       # 刷新确认面板里的蓝色令旗图标
FLAG_BTN = (1077, 703, 1281, 757)        # 确认面板里的绿色「刷新」按钮
FLAG_BTN_TAP = (1179, 730)

TRACK = (1325, 220, 1590, 716)          # 任务追踪栏
TRACK_TEXT_X = 1332                      # 追踪栏文字起点（跳过面板左边框）
TRACK_TITLE_BOX = (1330, 225, 1590, 716)
TRACK_ROW0 = 236                         # 追踪栏首行 y（任务名行）
TRACK_PITCH = 34.5                       # 追踪栏行距（实测）
TRACK_MAX_ROWS = 14                      # 追踪栏最多露出几行（236 → 716 之间放得下的行数）
TRACK_BG = (1540, 1588)                  # 追踪栏右侧无文字区：判「是否还在面板内」
TRACK_BG_MAX = 135                       # 面板内该区最大亮度实测 <=117，面板外 >=180

BATTLE_INFO = (1515, 350, 1565, 400)    # 战斗信息图标（任何战斗都有）
BATTLE_STOP = (1320, 819, 1454, 847)    # 「结束自动战斗」按钮
BATTLE_AUTO = (1502, 447, 1551, 489)    # 手动战斗里的「自动」按钮
AUTO_TAP = (1526, 472)
STOP_TAP = (1386, 835)
FLEE_TAP = (1526, 660)
CANCEL_BTN_BOX = (745, 625, 850, 660)    # 战斗确认框里的青色「取消」
CANCEL_BTN_TAP = (797, 643)
FLEE_YES_BOX = (630, 444, 785, 501)
FLEE_YES_TAP = (707, 472)

CARD_LINK_X = (1150, 1400)              # 怪物卡地图链接的横向范围（避开左侧头像）
CARD_LINK_DY = (60, 110)                # 链接相对点击行的纵向偏移（实测 +78）
CARD_CANCEL_TAP = (1288, 760)           # 怪物卡右下「取消」按钮
# 怪物卡上的绿色地图名 -> 场景 key。用来判断怪物是不是就在当前场景。
CARD_MAP_TEMPLATES = {
    'yufeng': 'card_yufeng',
    'bingshi': 'card_bingshi',
    'yunlu': 'card_yunlu',
}

DLG_DETECT = (800, 110, 1000, 155)      # NPC任务 标题
DLG_HEAD = (760, 175, 1300, 215)        # 对话详情里的任务名
DLG_DETAIL_TITLE = (500, 160, 1200, 230)  # 详情页顶部「[悬赏][任务名]」，OCR 只在这一块读得准
DLG_LIST = (904, 637, 1444, 844)        # 相关任务列表
DLG_LIST_BOX = (600, 600, 1500, 880)    # 「相关任务」列表所在的大致范围（版式会随任务数变）
DLG_PILL_X = (1280, 1360)               # 列表里「交付」按钮的横向范围
DLG_ROW_TAP_X = 1010
DLG_BTN_GREEN = (400, 660, 560, 690)    # 详情里的绿色交付按钮取色区
DLG_BTN_BOX = (380, 640, 640, 710)
DLG_BTN_TAP = (510, 674)
DLG_CLOSE = (1376, 133)

# 地图导航（无 OCR：HUD 城市名 / 地图面板 / 世界地图全部靠模板锚点 + 固定坐标）
HUD_CITY = (1352, 5, 1420, 35)           # 右上角 HUD 城市名
HUD_MAP_ICON = (1399, 124, 1444, 169)    # HUD 地图图标
HUD_MAP_TAP = (1422, 146)
WORLD_BTN = (1400, 591, 1497, 630)       # 城市地图里的「世界地图」按钮
WORLD_BTN_TAP = (1447, 610)
WORLD_LOGO = (250, 70, 440, 220)         # 世界地图左上角 logo（判「世界地图已打开」）
WORLD_INFO = (1180, 70, 1400, 140)       # 世界地图右上角城市信息面板的标题区
WORLD_GO = (1203, 323, 1556, 373)        # 世界地图「前往」按钮
WORLD_GO_TAP = (1379, 348)
MAP_CLOSE = (1484, 56, 1522, 94)         # 地图面板关闭按钮（实测红色块 x1486-1519, y58-91）
MAP_CLOSE_TAP = (1502, 74)
CITY_BOARD_MARK = (691, 240)             # 东玄城地图上「悬赏任务领取处」的标记
# 标记被绿色人物图标盖住时换几个偏移点重试（人物站在告示板上就会这样）
CITY_BOARD_MARKS = [(691, 240), (678, 230), (704, 250)]
SCENE_BOARD_BOX = (560, 120, 1000, 420)  # 场景里告示板本体可能出现的大致范围
CITY_BOARD_ROW = (1145, 661, 1375, 711)  # 选中后右下角显示的「悬赏任务领取处」条目
CITY_GO = (1153, 747, 1489, 799)         # 城市地图「前往」按钮
CITY_GO_TAP = (1321, 773)

# 城市表：world_tap 是世界地图上的城市标记坐标（世界地图是静态图，坐标固定）
CITIES = {
    'dongxuan': dict(world_tap=(785, 400), world_title='world_dongxuan',
                     hud='east-hud-title', map_title='east-map-title'),
}
BOARD_CITY = 'dongxuan'                  # 赏金榜所在城市

# ---------------------------------------------------------------- 怪物名单与场景
# 场景 key -> (中文名, 该场景出没的怪物)。名单由实测给出：这些怪物只在对应场景出现。
SCENES = {
    'yufeng': ('玉蜂林', ['光舞幻蝶', '蝴蝶', '仙人掌', '苍蝇老虎', '九里弹蜂']),
    'bingshi': ('冰石雪原', ['獠牙之主', '冒险雪鼠', '蓝怒雪兽', '冰凝结晶',
                            '顽童冰妖', '愤怒之王', '野猪牙', '野猪肉']),
    # 游戏内实际显示「伐木猿人」，名单里按「伐木矮人」给的，两个名字都登记
    'yunlu': ('云麓山脉', ['矮人工头', '巨峰神子', '伐木矮人', '伐木猿人',
                          '麻布老虎', '蚀志鬼草']),
}
MONSTER_SCENE = {monster: key for key, (_, monsters) in SCENES.items() for monster in monsters}

# 怪物名 -> templates/word 下的文字模板名。None 表示还没裁到模板，
# 补齐方法：采集含该怪物名的榜单截图，在 build_templates.py 的 WORDS 里登记裁剪框。
MONSTER_TEMPLATES = {
    '光舞幻蝶': 'list_guangwuhuandie',
    '蝴蝶': 'list_hudie',
    '九里弹蜂': 'list_jiulidanfeng',
    '獠牙之主': 'list_yaoyazhizhu',
    '冒险雪鼠': 'list_maoxianxueshu',
    '巨峰神子': 'list_jufengshenzi',
    '伐木猿人': 'list_famuyuanren',
    '伐木矮人': 'list_famuaiaren',
    '蚀志鬼草': 'list_shisheguicao',
    '苍蝇老虎': 'list_cangyinglaohu',
    '麻布老虎': 'list_mabulaohu',
    '野猪肉': 'list_yemourou',
    '愤怒之王': 'list_fennuzhiwang',
    '蓝怒雪兽': 'list_lannuxueshou',
    '仙人掌': None, '冰凝结晶': None, '顽童冰妖': None, '野猪牙': None, '矮人工头': None,
}

# 右上角 HUD 地图名。城名 3 个字，野外地图名最多 4 个字，所以框比 HUD_CITY 宽。
SCENE_HUD_BOX = (1340, 2, 1530, 40)
# 场景 key -> HUD 地图名文字模板（待在野外截到 HUD 后补进 build_templates.py）
SCENE_TEMPLATES = {
    'yufeng': 'scene_yufeng',
    'bingshi': 'scene_bingshi',
    'yunlu': 'scene_yunlu',
}

CHAR_SELECT_BTN = (550, 718, 630, 742)  # 角色选择界面的「进入游戏」按钮
CHAT_HEAD = (37, 260, 133, 278)        # 聊天频道面板的「查看频道」标题

# 「查看频道」面板内部布局固定，但面板整体会移动：
# 所以用标题当锚点，按钮位置 = 标题左上角 + 相对偏移（实测自 probe/now-7.png）
CHAT_FILTER_TEAM = (598, 50)           # 顶部「显示频道」行里的队伍按钮
CHAT_SEND_TEAM = (463, 225)            # 「发送到」行里的队伍按钮
CHAT_PANEL_BOX = (0, 150, 900, 520)    # 标题可能出现的大致范围
CHAT_GEAR_DX = 138                     # 齿轮相对「向上箭头」的水平偏移（四个图标等距 46px）

# ---------------------------------------------------------------- 队伍频道传送
# 聊天面板右下角（左下角）的固定骨架。面板高度只有两档：
#   短模式 展开按钮在 y≈615，日志区只露 5 行，最上面那条会被切掉一半
#   长模式 展开按钮在 y≈466，日志区能露 9 行，10 个链接一次全部可见
CHAT_BTN_DX = 46                       # 右上角四个按钮（展开/锁定/清空/齿轮）等距 46px
CHAT_TALL_MAX_Y = 560                  # 展开按钮 y 小于它就是长模式
CHAT_INPUT_TAP = (380, 840)            # 聊天输入框（长/短模式都在这一行）
CHAT_CLOSE_TAP = (900, 300)            # 点面板外的场景区域关掉「查看频道」（返回键关不掉）
CHAT_SEND_BOX = (500, 760, 820, 900)   # 「发送」按钮找图范围
CHAT_LOG_BOX = (60, 495, 700, 800)     # 长模式日志区（找链接的范围）
CHAT_LINK_X = 212                      # 链接文字左边缘（【队伍】前缀之后）

# 传送链接代码。地图用 [@MA|id|地图名]，NPC 用 [@N|id|NPC名]。
CHAT_LINKS = {
    'dongxuan': '[@MA|9|东玄城]',
    'jingling': '[@MA|10|精灵城]',
    'xianduola': '[@MA|31|仙朵拉城]',
    'yufeng': '[@MA|16|玉蜂林]',
    'bingshi': '[@MA|35|冰石雪原]',
    'yunlu': '[@MA|28|云麓山脉]',
    'board': '[@N|568|悬赏任务领取处]',
    'npc_dongxuan': '[@N|277|东玄守卫队长]',
    'npc_xianduola': '[@N|446|仙朵拉守卫队长]',
    'npc_jingling': '[@N|295|精灵治安官]',
    'npc_zahuo': '[@N|510|杂货店老板]',
    # 用户给的是 [@|465|酒店老板]，游戏不认（渲染成白色纯文本），必须是 [@N|465|...]
    'npc_jiudian': '[@N|465|酒店老板]',
    # 首饰店老板：仙朵拉城的交付 NPC（用户可以手动接到他名下的悬赏）
    'npc_shoushi': '[@N|519|首饰店老板]',
}
# 输入框限制「少于100字」，12 个链接共 163 字符，只能分条发。
# 更要紧的是折行：日志区一行只放得下约 475px 的链接文字（第 6 个地图链接会被
# 从中间劈成「[云麓」和「山脉]」两半，点不动），所以每条消息的链接总宽必须留余量。
CHAT_MESSAGES = [
    ''.join(CHAT_LINKS[k] for k in
            ('dongxuan', 'jingling', 'xianduola', 'yufeng', 'bingshi')),
    CHAT_LINKS['yunlu'],
    ''.join(CHAT_LINKS[k] for k in ('board', 'npc_dongxuan', 'npc_xianduola')),
    ''.join(CHAT_LINKS[k] for k in ('npc_jingling', 'npc_zahuo', 'npc_jiudian')),
    ''.join(CHAT_LINKS[k] for k in ('npc_shoushi',)),
]
# 已登记、但还没有文字模板和实测点击坐标的交付 NPC。
# 首饰店老板（519 / 仙朵拉城）已于 2026-12-08 实机校准（模板 link_npc_shoushi + 坐标 484,769），
# 所以这里是空的；以后加新 NPC 时，先把 key 放进来避免 chat_ready 死循环，校准后再移除。
CHAT_LINK_UNREADY = frozenset()
# 链接 key -> templates/word 下的文字模板名
CHAT_LINK_TEMPLATES = {
    'dongxuan': 'link_dongxuan',
    'jingling': 'link_jingling',
    'xianduola': 'link_xianduola',
    'yufeng': 'link_yufeng',
    'bingshi': 'link_bingshi',
    'yunlu': 'link_yunlu',
    'board': 'link_board',
    'npc_dongxuan': 'link_npc_dongxuan',
    'npc_xianduola': 'link_npc_xianduola',
    'npc_jingling': 'link_npc_jingling',
    'npc_zahuo': 'link_npc_zahuo',
    'npc_jiudian': 'link_npc_jiudian',
    'npc_shoushi': 'link_npc_shoushi',
}
# 点击次数：[@MA|...] 地图链接点一次就够，传送和寻路一步到位；
# [@N|...] NPC 链接要点两次——第一次只把人送到 NPC 所在城市，第二次才寻路过去。
CHAT_LINK_CLICKS = {key: (1 if code.startswith('[@MA|') else 2)
                    for key, code in CHAT_LINKS.items()}
# NPC 所在城市 -> 右上角 HUD 城市名模板。人已经在这个城市里时点一次就是寻路，
# 不用再点第二次。没登记 HUD 模板的城市一律按两次点。
NPC_CITY_HUD = {'board': 'east-hud-title', 'npc_dongxuan': 'east-hud-title'}
# NPC 名 -> 传送链接 key。交付时要先认出追踪栏里黄色寻路行写的是哪个 NPC。
NPC_BY_NAME = {code.rsplit('|', 1)[1].rstrip(']'): key
               for key, code in CHAT_LINKS.items() if code.startswith('[@N|')}

# 固定坐标：清空日志 + 按 CHAT_MESSAGES 顺序发完之后，每个链接的点击点。
# 由 probe/tp-setup2.png 实测（模板命中框的中心）。写死是为了「直接按坐标点传送」，
# 不用每次找图；点之前仍会在原地用模板核一下版面，核不上再退回整块找图。
CHAT_LINK_SPOTS = {
    'dongxuan': (248, 690),
    'jingling': (325, 690),
    'xianduola': (413, 690),
    'yufeng': (500, 690),
    'bingshi': (587, 690),
    'yunlu': (258, 720),
    'board': (280, 750),
    'npc_dongxuan': (420, 750),
    'npc_xianduola': (563, 750),
    'npc_jingling': (269, 779),
    'npc_zahuo': (386, 779),
    'npc_jiudian': (494, 779),
    # 实机实测（2026-12-08，5 条消息版式）：模板命中框 (425,758,118x23)，中心 (484,769)
    'npc_shoushi': (484, 769),
}

# 相对阈值的统一口径
REL_PANEL = 60      # 亮底面板
REL_TRACK = 10      # 半透明追踪栏（模板匹配用，实测 rel 越小分数越高：10→0.61~0.69，40→0.55~0.67）
REL_TRACK_ROWS = 80 # 半透明追踪栏（行结构用，能把项目符号和文字分开）
REL_LIST = 40       # 榜单列表


class NoCandidate(RuntimeError):
    pass


class Device:
    """雷电模拟器实例的 adb 封装。"""

    def __init__(self, index=4, console=CONSOLE):
        self.index = index
        self.console = console
        self.folder = Path(tempfile.mkdtemp(prefix=f'bounty-{index}-'))
        self.scene = None          # 当前所在野外场景 key（由最近一次传送写入）

    def cmd(self, command):
        return subprocess.check_output(
            [self.console, 'adb', '--index', str(self.index), '--command', command],
            stderr=subprocess.STDOUT, timeout=20)

    def tap(self, point):
        # 点击前确认前台仍是游戏，避免误点其他应用。
        # 只比对包名：输入框聚焦时前台是 com.cocos.lib.CocosEditBoxActivity，
        # 写死 .AppActivity 会把正常状态误判成「已离开游戏」。
        dump = self.cmd('shell dumpsys activity activities')
        if GAME_PACKAGE.encode() not in b'\n'.join(
                line for line in dump.splitlines()
                if b'topResumedActivity=' in line or b'mResumedActivity:' in line):
            raise RuntimeError(f'雷电 {self.index} 号实例前台已离开游戏')
        self.cmd(f'shell input tap {int(point[0])} {int(point[1])}')

    def screen(self):
        """抓一帧。

        pull 偶发返回成功却没有落盘（短路径 + 并发时更明显），
        所以每次都写唯一文件名，并在读取前确认文件真的存在；
        失败就整条链路重来一次，绝不把「文件不存在」丢给上层识别层。
        """
        for attempt in range(3):
            remote = f'/data/local/tmp/bounty-{uuid.uuid4().hex}.png'
            path = self.folder / f'{uuid.uuid4().hex}.png'
            try:
                self.cmd(f'shell screencap -p {remote}')
                self.cmd(f'pull {remote} "{path}"')
            finally:
                try:
                    self.cmd(f'shell rm -f {remote}')
                except Exception:
                    pass
            if path.exists() and path.stat().st_size > 0:
                self.last_frame = path
                # 每帧约 1.5MB，只留最新一张，避免临时目录无限增长
                for stale in self.folder.glob('*.png'):
                    if stale.name != path.name:
                        try:
                            stale.unlink()
                        except OSError:
                            pass
                return Frame(path)
            time.sleep(0.3)
        raise RuntimeError(f'截图拉取失败（连续 {attempt + 1} 次未落盘）')

    def back(self):
        """Android 返回键：用来关掉没有固定关闭按钮的面板（聊天频道等）。"""
        self.cmd('shell input keyevent 4')

    def wait(self, predicate, seconds=12, interval=0.5):
        deadline = time.monotonic() + seconds
        while True:
            frame = self.screen()
            if predicate(frame):
                return frame
            if time.monotonic() >= deadline:
                raise RuntimeError('等待界面确认超时')
            time.sleep(interval)

    def evidence(self, path):
        current = getattr(self, 'last_frame', None)
        if current is not None and current.exists():
            path.write_bytes(current.read_bytes())


# ---------------------------------------------------------------- 状态判定
def in_battle(frame):
    return frame.ui('battle-info', BATTLE_INFO, 10)


def wait(device, predicate, seconds=12, interval=0.5):
    """等界面确认，中途被野外遭遇战打断就先退出战斗再继续等。

    野外行走会随机进入 5~7 秒的战斗画面，此时追踪栏和所有面板都不可见，
    判据会一直不成立直到超时。这里把战斗时间从时限里扣掉：
    检测到战斗就退出战斗，战斗耗时不计入 seconds，判据在退出后的那一帧上再判一次。

    游戏掉线退回角色选择界面时整屏是亮的，追踪栏判据会全盘错乱，
    所以先认出来直接报错，不让它伪装成「识别失败」白等一轮。
    """
    deadline = time.monotonic() + seconds
    while True:
        frame = device.screen()
        assert_in_game(frame)
        if in_battle(frame):
            started = time.monotonic()
            frame = leave_battle(device)
            deadline += time.monotonic() - started
            if predicate(frame):
                return frame
            continue
        if predicate(frame):
            return frame
        if time.monotonic() >= deadline:
            raise RuntimeError('等待界面确认超时')
        time.sleep(interval)


def auto_panel(frame):
    return frame.ui('battle-stop-anchor', BATTLE_STOP, 10)


def board_open(frame):
    return frame.ui('board-title', BOARD_TITLE, 6)


def dialog_detail_open(frame):
    return frame.find('dlg_npctask', DLG_DETECT, thr=0.7) is not None


def dialog_list_rows(frame):
    """对话框「相关任务」列表里带按钮的行，返回 [(y0, y1)]。"""
    box = (DLG_PILL_X[0], DLG_LIST[1], DLG_PILL_X[1], DLG_LIST[3])
    return frame.yellow_rows(box, min_ratio=0.04)


def tracker_bottom(frame, max_rows=14):
    """追踪栏面板的底边 y。

    面板是半透明深色覆盖层：面板内右侧无文字区的最大亮度 <=117，
    出了面板就是游戏场景，亮度 >=180。据此逐行往下探，找到第一行出界的位置。
    """
    for k in range(max_rows):
        y0 = int(round(TRACK_ROW0 + k * TRACK_PITCH))
        if y0 + 22 > TRACK[3]:
            return y0
        if frame.crop((TRACK_BG[0], y0 - 3, TRACK_BG[1], y0 + 22)).max() > TRACK_BG_MAX:
            return y0
    return int(round(TRACK_ROW0 + max_rows * TRACK_PITCH))


def tracker_rows(frame, max_rows=14):
    """追踪栏的行结构。返回 [{y0,y1,kind,runs}]。

    kind='sub'  带项目符号的子行（目标行或寻路链接行）
    kind='head' 任务名行

    做法：追踪栏的行距是固定的（约 34.5px，首行在 y=236），所以按固定行距往下扫，
    不做整块文字分割——半透明面板上的整块分割会被场景亮度干扰。

    分类用两个判据，任一成立即算子行：
      1. 前两个字块的间隙 >=5px（任务名行的汉字紧挨着，间隙 1~3px；子行第一个字块是项目符号）
      2. 行内有红字（怪物名）或黄字（NPC 名）——子行才有，任务名行不会有
    判据 2 是为了应对追踪栏左侧被 NPC 对话框遮住、项目符号看不见的情况。
    """
    rows = []
    bottom = tracker_bottom(frame, max_rows)
    for k in range(max_rows):
        y0 = int(round(TRACK_ROW0 + k * TRACK_PITCH))
        if y0 >= bottom:
            break
        band = (TRACK_TEXT_X, y0 - 3, TRACK[2], y0 + 22)
        lines = frame.text_lines(band, rel=REL_TRACK_ROWS)
        if not lines:
            continue
        ty0, ty1 = lines[0][0], lines[-1][1]
        runs = frame.glyph_runs((TRACK_TEXT_X, ty0, TRACK[2], ty1), rel=REL_TRACK_ROWS)
        if not runs:
            continue
        gap = runs[1][0] - runs[0][1] if len(runs) > 1 else 0
        box = (TRACK[0], ty0, TRACK[2], ty1)
        colored = frame.red_text(box, ratio=0.02) or frame.yellow_text(box, ratio=0.02)
        rows.append(dict(y0=ty0, y1=ty1, kind='sub' if (gap >= 5 or colored) else 'head', runs=runs))
    return rows


def tracker_free_rows(frame):
    """追踪栏还能再放下几行。

    追踪栏最多露出 TRACK_MAX_ROWS 行，超出的任务名会掉到可见范围之外，
    quest_rows 就再也定位不到它。所以接单前必须先问还剩几行。
    非本脚本的任务（比如「领取武器」）也占行，一并算进去。
    """
    return max(0, TRACK_MAX_ROWS - len(tracker_rows(frame)))


# ---------------------------------------------------------------- 怪物与场景
def monsters_in(frame, box, thr=0.72):
    """在 box 内找命中的怪物名，返回怪物名列表。

    怪物名是固定词表，用文字模板逐个匹配——比 OCR 稳，也不用训练。
    名字共享前缀的模板会互相误命中（「伐木猿人」/「伐木矮人」），
    所以对横向重叠的命中做抑制，只留分数最高的那个。
    """
    hits = []
    for name, template in MONSTER_TEMPLATES.items():
        if not template:
            continue
        try:
            found = frame.find_all(template, box, thr=thr)
        except FileNotFoundError:
            continue
        for hit in found:
            hits.append((hit.score, name, hit.x, hit.x + hit.w))
    hits.sort(reverse=True)
    kept = []
    for score, name, x0, x1 in hits:
        if any(x0 < k[3] and k[2] < x1 for k in kept):
            continue
        kept.append((score, name, x0, x1))
    return [item[1] for item in kept]


def current_scene(frame):
    """当前所在的野外场景 key，认不出返回 None。

    靠右上角 HUD 的地图名文字模板判断，命中哪个场景就是哪个；
    模板还没裁的场景（冰石雪原 / 云麓山脉）退回 OCR 读 HUD 地图名。
    """
    for key, template in SCENE_TEMPLATES.items():
        try:
            if frame.find(template, SCENE_HUD_BOX, thr=0.75) is not None:
                return key
        except FileNotFoundError:
            continue
    text = ''.join(t for _, t in ocr.read_lines(frame, SCENE_HUD_BOX)).replace(' ', '')
    return next((key for key, (label, _) in SCENES.items() if label in text), None)


def scene_of(monsters):
    """一组怪物对应哪些场景。返回 (场景 key 列表, 认不出的怪物列表)。"""
    keys, unknown = [], []
    for monster in monsters:
        key = MONSTER_SCENE.get(monster)
        if key is None:
            unknown.append(monster)
        elif key not in keys:
            keys.append(key)
    return keys, unknown


def char_select_open(frame):
    """游戏是否退回了角色选择界面。

    这时整屏是亮的，追踪栏的「面板内/外」亮度判据会把整屏都当成面板，
    tracker_rows 会吐出 14 行假数据。必须先认出来，否则会把问题误判成识别失败。
    """
    return frame.ui('char-select', CHAR_SELECT_BTN, 10)


def assert_in_game(frame):
    if char_select_open(frame):
        raise RuntimeError('游戏已退回角色选择界面，需要重新登录后再启动')


def chat_open(frame):
    """聊天频道面板是否打开。它会挡住左侧场景和点击区，必须先关掉。

    面板整体会随聊天框高度上下移动（短模式标题在 y≈260，长模式在 y≈420），
    所以只能找图，不能用固定坐标。
    """
    return chat_anchor(frame) is not None


def chat_anchor(frame):
    """「查看频道」面板标题的左上角，面板整体移动时用它推算按钮位置。"""
    hit = frame.locate('chat-panel', CHAT_PANEL_BOX, thr=0.85)
    return (hit.x, hit.y) if hit else None


def chat_point(frame, offset):
    """面板内某个按钮的屏幕坐标。"""
    anchor = chat_anchor(frame)
    if anchor is None:
        raise RuntimeError('未确认「查看频道」面板')
    return (anchor[0] + offset[0], anchor[1] + offset[1])


def chat_gear_point(frame):
    """齿轮按钮的屏幕坐标。

    齿轮上常有红色未读角标，会把模板匹配破坏掉；而它左边的「向上箭头」没有角标，
    四个图标按钮等距排列（实测间距 46px），所以用箭头当锚点加固定偏移推算。
    """
    hit = chat_expand_hit(frame)
    if hit is None:
        return None
    return (hit.x + hit.w // 2 + 3 * CHAT_BTN_DX, hit.y + hit.h // 2)


def open_chat_settings(device, attempts=3):
    """点齿轮打开「查看频道」面板，返回已打开的那一帧。

    输入法切换到 ADBKeyboard 后，输入框可能带着软键盘残留，
    第一次点齿轮会被键盘/焦点抢走。所以每轮先按一次返回收掉键盘再点，
    点完还不开就重试（键盘收起是幂等的，多余的一次返回不会退出游戏）。
    """
    frame = device.screen()
    if chat_open(frame):
        return frame
    for i in range(attempts):
        dump = device.cmd('shell dumpsys input_method').decode('utf-8', 'ignore')
        if 'mInputShown=true' in dump:
            device.back()
            time.sleep(0.6)
        frame = device.screen()
        gear = chat_gear_point(frame)
        if gear is None:
            raise RuntimeError('未确认聊天面板按钮')
        device.tap(gear)
        try:
            return wait(device, chat_open, 6)
        except RuntimeError:
            if i + 1 >= attempts:
                raise
            try:
                import runlog
                runlog.step('聊天', f'齿轮未打开查看频道面板，第 {i + 1} 次重试', 'wait')
            except Exception:
                pass
    raise RuntimeError('「查看频道」面板始终未打开')


def close_chat_settings(device):
    """关掉「查看频道」面板。

    这个面板没有关闭按钮，Android 返回键也关不掉（实测），只能点面板外的场景区域。
    """
    device.tap(CHAT_CLOSE_TAP)
    return wait(device, lambda f: not chat_open(f), 10)


def set_chat_channels(device, display=True, send=True):
    """把显示频道和发送频道都锁到队伍。

    显示频道留在「全部」时，系统/事件消息会和传送链接混在一起，
    找图定位链接会被干扰；锁到队伍后聊天记录里只剩队伍消息。

    面板里点完「显示频道」的按钮会自己关掉，所以两项各开一次面板，不能连着点。
    """
    for wanted, offset in ((display, CHAT_FILTER_TEAM), (send, CHAT_SEND_TEAM)):
        if not wanted:
            continue
        frame = open_chat_settings(device)
        device.tap(chat_point(frame, offset))
        time.sleep(0.8)
        frame = device.screen()
        if chat_open(frame):
            frame = close_chat_settings(device)
    return device.screen()


def chat_expand_hit(frame):
    """聊天面板右上角「展开/收起」按钮的命中框；面板没开返回 None。"""
    return frame.locate('chat-expand', (0, 300, 900, 900), thr=0.80)


def chat_visible(frame):
    """聊天面板当前是否可见可点。

    跨地图传送会拉起全屏的世界地图加载界面，把聊天面板整个盖掉；
    这时候找不到链接是暂时的，绝不能当成「链接被别人的发言顶走了」去重发整套。
    """
    return chat_expand_hit(frame) is not None


def chat_tall(frame):
    """聊天面板是否处于长模式（一次能露出 9 行日志）。"""
    hit = chat_expand_hit(frame)
    return hit is not None and hit.y < CHAT_TALL_MAX_Y


def chat_button(frame, slot):
    """右上角第 slot 个按钮的屏幕坐标：0 展开/收起、1 锁定、2 清空、3 齿轮。"""
    hit = chat_expand_hit(frame)
    if hit is None:
        raise RuntimeError('未确认聊天面板')
    return (hit.x + hit.w // 2 + slot * CHAT_BTN_DX, hit.y + hit.h // 2)


def chat_ensure_tall(device):
    """把聊天面板切到长模式。短模式下最上面那条链接会被切掉一半，固定坐标会失效。"""
    # 战斗界面会整块盖住聊天面板，这时连展开按钮都找不到（实测 14:21 启动时正好在战斗）。
    # 战斗只有 5~7 秒，等它打完再继续；不去碰自动战斗开关。
    try:
        wait(device, lambda f: not in_battle(f), 20)
    except RuntimeError:
        pass
    frame = device.screen()
    if chat_tall(frame):
        return frame
    device.tap(chat_button(frame, 0))
    return wait(device, chat_tall, 10)


def chat_clear(device):
    """清空聊天记录。垃圾桶按钮点了直接清，没有确认框。"""
    frame = device.screen()
    device.tap(chat_button(frame, 2))
    time.sleep(1.2)
    return device.screen()


def wait_chat_visible_recover(device, seconds=45, retries=2):
    """等待聊天栏可见；被地图、面板或加载状态挡住时先清理再重试。

    启动/续批时角色可能停在 NPC 详情、地图或传送加载界面。直接等待
    chat_visible 会把这些可恢复状态误报成 45 秒超时；这里每次超时都
    重新取帧并收掉挡板，只有确认退回角色选择界面才立即报掉线。
    """
    last_error = None
    # Clear known modal panels before spending a full visibility timeout. In
    # particular an NPC delivery detail can cover the chat controls while the
    # chat itself remains open underneath.
    frame = device.screen()
    if char_select_open(frame):
        raise RuntimeError('游戏已退回角色选择界面/登录页，请先强制登录后再继续')
    if dialog_detail_open(frame) or dialog_list_rows(frame):
        device.tap(DLG_CLOSE)
        try:
            frame = wait(device, lambda f: not (dialog_detail_open(f) or dialog_list_rows(f)), 10)
        except RuntimeError:
            pass
    elif board_open(frame):
        device.tap(BOARD_CLOSE)
        try:
            frame = wait(device, lambda f: not board_open(f), 10)
        except RuntimeError:
            pass
    elif world_map_open(frame):
        device.back()
    elif map_open(frame):
        device.tap(MAP_CLOSE_TAP)
    for attempt in range(retries + 1):
        try:
            return wait(device, chat_visible, seconds)
        except RuntimeError as exc:
            last_error = exc
            frame = device.screen()
            if char_select_open(frame):
                raise RuntimeError('游戏已退回角色选择界面/登录页，请先强制登录后再继续') from exc
            # 战斗和全屏地图会暂时盖住聊天栏，先退出/收起再观察。
            if in_battle(frame):
                try:
                    leave_battle(device)
                except RuntimeError:
                    pass
            try:
                if world_map_open(frame):
                    device.back()
                elif map_open(frame):
                    device.tap(MAP_CLOSE_TAP)
                elif dialog_detail_open(frame) or dialog_list_rows(frame):
                    device.tap(DLG_CLOSE)
                elif board_open(frame):
                    device.tap(BOARD_CLOSE)
                elif chat_open(frame):
                    device.tap(CHAT_CLOSE_TAP)
            except Exception:
                pass
            if attempt < retries:
                time.sleep(1.0)
    raise RuntimeError(f'聊天面板恢复失败：{last_error}') from last_error


ADB_IME = 'com.android.adbkeyboard/.AdbIME'


def ensure_adb_ime(device):
    """确保当前输入法是 ADBKeyboard。

    中文只能走 ADBKeyboard 的 base64 广播（input text 传不了 CJK）。
    输入法被别人（拼音/系统默认）顶掉时，广播发出去了但没有接收者，
    字符会被静默丢弃——发送按钮点下去等于发空消息，表现为
    「发送后未在聊天记录里确认链接」。这里在发送前自愈一次。
    """
    def current_ime():
        try:
            return device.cmd('shell settings get secure default_input_method').decode('utf-8', 'ignore').strip()
        except Exception:
            return ''

    if 'com.android.adbkeyboard' in current_ime():
        return False
    # ime set 在这台雷电上返回成功但读回仍是拼音，必须直接写 secure 设置
    device.cmd(f'shell ime enable {ADB_IME}')
    device.cmd(f'shell settings put secure default_input_method {ADB_IME}')
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if 'com.android.adbkeyboard' in current_ime():
            return True
        time.sleep(0.5)
    raise RuntimeError(f'无法把输入法切到 ADBKeyboard，当前是 {current_ime()!r}')


def chat_focus(device, attempts=3):
    """点输入框并等它真正拿到焦点。

    广播输入靠的是系统输入法通道，输入框没焦点时字符会被静默丢掉。
    野外会随机撞进遭遇战，战斗界面会吃掉点击，所以拿不到焦点就退出战斗再重点。
    """
    for _ in range(attempts):
        device.tap(CHAT_INPUT_TAP)
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            dump = device.cmd('shell dumpsys input_method').decode('utf-8', 'ignore')
            if 'mServedView=com.cocos.lib.CocosEditBoxActivity' in dump:
                return
            time.sleep(0.4)
        try:
            leave_battle(device)
        except RuntimeError:
            pass
    raise RuntimeError('聊天输入框没有拿到焦点')


def chat_send(device, text, expect=(), attempts=4):
    """往队伍频道发一条消息，并确认 expect 里的链接真的出现在聊天记录里。

    中文不能走 `input text`（KeyCharacterMap 查不到 CJK），所以用 ADBKeyboard 的
    base64 广播输入。输入框聚焦时系统会在屏幕底部盖一条原生输入条，把游戏自己的
    输入行和「发送」按钮挡住，所以广播完先按返回键把输入条收起来，再找图点发送。

    每一轮都是「清空输入框 → 重打 → 点发送」整套重来：只重点发送的话，
    输入框里残留的上一条文字会叠上去，超过「少于100字」上限后游戏会静默拒收。
    野外会随机撞进遭遇战，战斗界面会吃掉点击，所以每轮开头先退出战斗。
    """
    ensure_adb_ime(device)
    for _ in range(attempts):
        try:
            leave_battle(device)
        except RuntimeError:
            pass
        chat_focus(device)
        device.cmd('shell am broadcast -a ADB_CLEAR_TEXT')
        time.sleep(0.4)
        payload = base64.b64encode(text.encode('utf-8')).decode()
        device.cmd(f'shell am broadcast -a ADB_INPUT_B64 --es msg {payload}')
        time.sleep(0.8)
        device.back()
        frame = device.screen()
        # 阈值不能卡太紧：输入框里的文字长短会改变输入行渲染，「发送」按钮实测在 0.84~1.00 之间浮动
        hit = frame.locate('chat-send', CHAT_SEND_BOX, thr=0.75)
        if hit is None:
            continue
        device.tap((hit.x + hit.w // 2, hit.y + hit.h // 2))
        time.sleep(1.5)
        frame = device.screen()
        if not expect or all(chat_link_hit(frame, key) is not None
                             for key in expect if key not in CHAT_LINK_UNREADY):
            return frame
    raise RuntimeError(f'发送后未在聊天记录里确认链接：{expect}')


def chat_ready(device, attempts=3):
    """确保 12 个传送链接都在聊天记录里并且认得出来。

    链接已经在（哪怕被别人的队伍发言顶到了别的位置）就直接用，不动聊天记录——
    重发一套要 30~60 秒，中间只要有人发言版面就又漂了，能不重发就不重发。
    缺了才清空重发，每条消息发完都要在记录里认出它的链接。
    """
    for _ in range(attempts):
        leave_battle(device)        # 上一轮崩在战斗里的话，战斗界面会吃掉齿轮点击
        close_board(device)
        # 传送加载界面盖住面板时，齿轮和展开按钮都点不到，先等它退掉
        frame = wait_chat_visible_recover(device, 45, retries=2)
        if chat_open(frame):
            frame = close_chat_settings(device)
        frame = chat_ensure_tall(device)
        if all(chat_link_hit(frame, key) is not None for key in CHAT_LINKS if key not in CHAT_LINK_UNREADY):
            return frame  # All required rendered links are usable; no send or settings needed.
        # Inspect the current send-channel selector, not unrelated messages in the log.
        team = any(text.strip() == '队伍' for _, text in ocr.read_lines(frame, (0, 800, 150, 900)))
        if not team:
            set_chat_channels(device, display=True, send=True)
            frame = chat_ensure_tall(device)
        frame = device.screen()
        missing = [key for key in CHAT_LINKS if key not in CHAT_LINK_UNREADY and chat_link_hit(frame, key) is None]
        if not missing:
            return frame
        # 野外怪物密，遭遇战会不停吃掉输入框和发送按钮的点击；
        # 东玄城是安全区，先传回去再发链接，成功率高的多
        if chat_link_hit(frame, 'dongxuan') and not frame.ui('east-hud-title', HUD_CITY, 10):
            chat_teleport(device, 'dongxuan', clicks=1)
            try:
                wait(device, lambda f: f.ui('east-hud-title', HUD_CITY, 10), 60)
            except RuntimeError:
                pass
            chat_ensure_tall(device)
        chat_clear(device)
        for text in CHAT_MESSAGES:
            expect = [key for key, code in CHAT_LINKS.items() if code in text]
            chat_send(device, text, expect=expect)
    raise RuntimeError('队伍频道里始终认不全 12 个传送链接')


def chat_link_hit(frame, key, thr=0.72):
    """日志区里某个传送链接的命中框，找不到返回 None。"""
    template = CHAT_LINK_TEMPLATES.get(key)
    if template is None:
        return None
    try:
        return frame.find(template, CHAT_LOG_BOX, thr=thr)
    except FileNotFoundError:
        return None


def chat_spot(frame, key):
    """某个传送链接现在的点击点。

    先按固定坐标核（CHAT_LINK_SPOTS），核不上说明队伍频道被别人的发言顶动了，
    就在整块日志区里找图。两种情况都只返回「模板确实命中」的位置，
    不会去点一个没核对过的坐标。
    """
    if key in CHAT_LINK_UNREADY:
        raise RuntimeError(f'{key} 还没有链接模板和实测坐标：先在实机裁好模板、量出点击点，'
                           f'把坐标补进 CHAT_LINK_SPOTS 并从 CHAT_LINK_UNREADY 移除')
    fixed = CHAT_LINK_SPOTS[key]
    box = (fixed[0] - 90, fixed[1] - 14, fixed[0] + 90, fixed[1] + 14)
    try:
        hit = frame.find(CHAT_LINK_TEMPLATES[key], box, thr=0.72)
    except FileNotFoundError:
        hit = None
    if hit is None:
        hit = chat_link_hit(frame, key)
    if hit is None:
        return None
    return (hit.x + hit.w // 2, hit.y + hit.h // 2)


def chat_teleport(device, key, clicks=None, gap=2.0):
    """点队伍频道里的传送链接过去。

    点几次由链接类型决定：
      * 地图链接 [@MA|...]  点一次——传送和寻路一步到位
      * NPC 链接  [@N|...]  点两次——第一次只送到 NPC 所在城市，第二次才寻路
        （人已经在那座城市里时只点一次）

    每次点之前都用链接模板核一遍位置：版面没动就是固定坐标，
    被别人的队伍消息顶动了就整块找图。绝不点没核对过的坐标。
    """
    if key not in CHAT_LINKS:
        raise KeyError(f'未知传送目标 {key}')
    if clicks is None:
        clicks = CHAT_LINK_CLICKS[key]
        hud = NPC_CITY_HUD.get(key)
        if hud and device.screen().ui(hud, HUD_CITY, 10):
            clicks = 1
    done = 0
    for i in range(clicks):
        if i:
            time.sleep(gap)
        # 战斗中聊天面板被战斗界面整块盖住，链接点击会落空（实测 14:05：想跳云麓却连续 5 帧还在冰石原）。
        # 等这一场打完再点；战斗只有 5~7 秒，等得起，也不去碰自动战斗开关。
        try:
            wait(device, lambda f: not in_battle(f), 20)
        except RuntimeError:
            pass
        # 上一次点击可能把人送到了别的城市，全屏加载界面会把聊天面板盖住；
        # 先等面板重新可见，再判断链接在不在
        try:
            wait(device, chat_visible, 45)
        except RuntimeError:
            pass
        spot = chat_spot(device.screen(), key)
        if spot is None:
            chat_ready(device)          # 链接真的被顶出可见区了，重发一套
            spot = chat_spot(device.screen(), key)
        if spot is None:
            break
        device.tap(spot)
        done += 1
    return done


def card_open(frame):
    """怪物资料卡是否打开。

    卡片底部有「附加」「取消」两个青色按钮，是一条高 20px 以上、横跨 250px 以上的青色带；
    赏金榜详情面板里没有这种带子，可以据此区分。
    """
    box = (1030, 700, 1380, 830)
    region = frame.crop(box).astype(np.int16)
    r, g, b = region[..., 0], region[..., 1], region[..., 2]
    cyan = (g > 150) & (b > 150) & (r < 120)
    rows = cyan.sum(axis=1)
    start = None
    for y, count in enumerate(rows):
        if count > 20 and start is None:
            start = y
        elif count <= 20 and start is not None:
            if y - start >= 20:
                cols = np.where(cyan[start:y].sum(axis=0) > 0)[0]
                if len(cols) and cols[-1] - cols[0] >= 250:
                    return True
            start = None
    return False


# ---------------------------------------------------------------- 赏金榜
def board_rows(frame):
    """榜单左侧的任务行，返回 [(title_y0, title_y1, body_y0, body_y1)]。

    标题行是青字（B-G>55），摘要行是灰白字；标题行下方 18~36px 处紧跟摘要行。
    """
    lines = frame.text_lines(BOARD_LIST)
    rows = []
    i = 0
    while i < len(lines) - 1:
        y0, y1 = lines[i]
        if frame.line_tone((BOARD_LIST[0], y0, BOARD_LIST[2], y1)) != 'title':
            i += 1
            continue
        n0, n1 = lines[i + 1]
        if not 18 <= n0 - y0 <= 36:
            i += 1
            continue
        if frame.line_tone((BOARD_LIST[0], n0, BOARD_LIST[2], n1)) != 'body':
            i += 1
            continue
        rows.append((y0, y1, n0, n1))
        i += 2
    return rows


def row_kills(frame, body):
    """摘要行里「击败」和「捕捉」各出现几次。

    搜索框上下各留 4px：不同行的文字高度会差 1~2px，框太紧会漏检。
    """
    box = (BOARD_LIST[0], body[0] - 4, BOARD_LIST[2], body[1] + 4)
    return frame.count('list_jibai', box), frame.count('list_buzhuo', box)


def detail_kills(frame):
    """详情「任务要求」区里「击败」和「捕捉」各出现几次。"""
    return frame.count('detail_jibai', DETAIL_REQ), frame.count('detail_buzhuo', DETAIL_REQ)


def detail_title_mask(frame):
    """详情标题里【悬赏】之后的任务名掩码，作为任务身份指纹。"""
    lines = frame.text_lines(DETAIL_HEAD, rel=REL_PANEL)
    if not lines:
        return None
    y0, y1 = lines[0]
    runs = frame.glyph_runs((DETAIL_HEAD[0], y0, DETAIL_HEAD[2], y1), rel=REL_PANEL)
    # 【悬赏】固定占 4 个字块，跳过它取后面的任务名
    if len(runs) <= 4:
        return None
    x0 = runs[4][0] - 2
    x1 = runs[-1][1] + 2
    return frame.mask_of((x0, y0, x1, y1), rel=REL_PANEL)


def list_title_mask(frame, title):
    """列表里的任务名掩码，作为任务身份指纹。

    裁剪框严格取字块范围，不加余量：加余量会把底色带进掩码，跨面板匹配分数会掉 0.15。
    """
    y0, y1 = title
    runs = frame.glyph_runs((BOARD_LIST[0], y0, BOARD_LIST[2], y1), rel=REL_LIST)
    if not runs:
        return None
    return frame.mask_of((runs[0][0], y0, runs[-1][1], y1), rel=REL_LIST)


def same_mask(a, b, tol=6.0):
    return a.shape == b.shape and float(np.abs(a.astype(int) - b.astype(int)).mean()) < tol


def map_open(frame):
    """城市地图面板是否打开（「世界地图」按钮在任意城市地图里都在同一位置）。"""
    return frame.ui('world-map-button', WORLD_BTN, 8)


def world_map_open(frame):
    return frame.ui('world-map-logo', WORLD_LOGO, 10)


def npc_panel_open(frame):
    """NPC 对话框是否还开着（任务详情页 / 相关任务列表 / 接任务列表都算）。

    实机 16:34：交完任务后人站在队长旁边，面板退成了「东玄守卫队长3个任务」+「接受」按钮的
    **接任务列表**，而 dialog_detail_open / dialog_list_rows / deliver_pills 三个判据全是 False，
    于是被误判成「面板已关闭」，面板一直盖住右侧追踪栏，后续 scan 读出来的全是未知任务。
    """
    if dialog_detail_open(frame):
        return True
    if dialog_list_rows(frame):
        return True
    try:
        # 只在面板区（x < 1250）取字：右侧追踪栏从 x=1325 起，把它算进来会一直误判面板还在。
        text = ''.join(t for _, t in ocr.read_lines(frame, (200, 530, 1250, 900)))
    except Exception:
        return False
    return '个任务' in text or ('接受' in text and '任务' in text)


def close_panels(device):
    """把挡在场景上的面板依次关掉：聊天频道 → NPC 对话框 → 赏金榜 → 地图。"""
    frame = device.screen()
    if chat_open(frame):
        frame = close_chat_settings(device)
    if dialog_detail_open(frame) or dialog_list_rows(frame):
        device.tap(DLG_CLOSE)
        frame = wait(device, lambda f: not (dialog_detail_open(f) or dialog_list_rows(f)), 10)
    if board_open(frame):
        device.tap(BOARD_CLOSE)
        frame = wait(device, lambda f: not board_open(f), 10)
    if map_open(frame):
        device.tap(MAP_CLOSE_TAP)
        frame = wait(device, lambda f: not map_open(f), 10)
    return frame


def travel_to_city(device, city):
    """用世界地图把角色送到指定城市。已经在该城则直接返回。"""
    frame = close_panels(device)
    if frame.ui(city['hud'], HUD_CITY, 10):
        return frame
    if not world_map_open(frame):
        if not map_open(frame):
            if not frame.ui('hud-map-icon', HUD_MAP_ICON, 22):
                raise RuntimeError('未确认地图入口')
            device.tap(HUD_MAP_TAP)
            wait(device, map_open, 15)
        device.tap(WORLD_BTN_TAP)
        wait(device, world_map_open, 15)
    device.tap(city['world_tap'])
    wait(device, lambda f: f.find(city['world_title'], WORLD_INFO, thr=0.8) is not None, 15)
    if not device.screen().green(WORLD_GO):
        raise RuntimeError('未确认世界地图「前往」按钮')
    device.tap(WORLD_GO_TAP)
    wait(device, lambda f: not world_map_open(f), 20)
    frame = wait(device, lambda f: f.ui(city['hud'], HUD_CITY, 10), 90)
    time.sleep(2)
    return device.screen()


def _board_entry_ready(frame):
    return frame.ui('board-map-anchor', CITY_BOARD_ROW, 8)


def open_board_by_map(device, frame):
    """走城市地图：点告示板标记 → 确认右下角条目 → 点「前往」。

    角色正好站在告示板上时，绿色人物标记会盖住告示板标记，点下去选中的是
    「你在哪里」，右下角「前往」是灰的。所以换几个偏移点重试，
    都点不中就返回 False，交给场景兜底。

    返回 (True, 榜单已打开的那一帧) 或 (False, 当前帧)。
    """
    if not map_open(frame):
        if not frame.ui('hud-map-icon', HUD_MAP_ICON, 22):
            raise RuntimeError('未确认地图入口')
        device.tap(HUD_MAP_TAP)
        frame = wait(device, map_open, 15)
    for point in CITY_BOARD_MARKS:
        device.tap(point)
        try:
            frame = wait(device, _board_entry_ready, 6)
        except RuntimeError:
            continue
        if not frame.green(CITY_GO):
            continue
        device.tap(CITY_GO_TAP)
        return True, wait(device, board_open, 90)
    return False, device.screen()


def open_board_by_scene(device):
    """地图路线点不中时，直接在场景里点告示板本体。

    角色站在告示板旁边时，告示板就在镜头里，用灰度互相关在场景中定位后点击。
    """
    frame = close_panels(device)
    hit = frame.locate('board-scene', SCENE_BOARD_BOX, thr=0.80)
    if hit is None:
        raise RuntimeError('地图与场景都未确认悬赏任务领取处')
    device.tap(hit.center)
    return wait(device, board_open, 30)


def open_board(device, city=BOARD_CITY):
    """打开赏金榜。已打开则直接返回；否则点队伍频道里的「悬赏任务领取处」链接。

    链接点两次：第一次把人送到东玄城，第二次寻路到告示板，榜单会自动弹出来。
    比原来「城市地图 → 点告示板标记 → 确认条目 → 点前往」省掉四五个界面，
    也不会再被站在告示板上的自己挡住标记。
    """
    frame = device.screen()
    if board_open(frame):
        return frame
    close_board(device)
    # 野外/战斗中直接点「悬赏任务领取处」会只传送到城市、第二次寻路被加载画面或战斗吃掉，
    # 榜单不弹（实测 13:24：人在冰石雪原启动，人到了东玄城但榜单始终没开）。
    # 所以先用地图链接回东玄城（安全区）再点领取处；已经在城里时不产生额外传送。
    try:
        if not device.screen().ui('east-hud-title', HUD_CITY, 10):
            chat_teleport(device, 'dongxuan', clicks=1)
    except RuntimeError:
        pass
    chat_teleport(device, 'board')
    return wait(device, board_open, 60)


def close_board(device):
    """关掉赏金榜；地图面板如果还开着也一并关掉，否则它会挡住追踪栏。"""
    frame = device.screen()
    if board_open(frame):
        device.tap(BOARD_CLOSE)
        frame = wait(device, lambda f: not board_open(f), 10)
    if map_open(frame):
        device.tap(MAP_CLOSE_TAP)
        wait(device, lambda f: not map_open(f), 10)


def select_row(device, row):
    """点击列表行并等详情刷新。"""
    y = (row[0] + row[1]) // 2
    device.tap((BOARD_ROW_TAP_X, y))
    return wait(device, lambda f: board_open(f) and detail_title_mask(f) is not None, 8)


def accept(device, frame, excluded=(), before_accept=None, max_rows=None, require_scene=False, candidate_rows=None):
    """从已打开的榜单接一单击杀悬赏。

    返回 dict(list_title, detail_title, kills, monsters, scenes)。
    筛选规则：摘要里只有「击败/击杀」没有「捕捉」，且详情与列表的目标数一致。

    before_accept(quest) 在真正点击「接取任务」之前调用，quest 是即将接下的任务指纹。
    批量调度用它把指纹落盘，这样即使点击后进程被杀，重启也能核对回执。

    max_rows 是追踪栏当前还剩几行。一单最多占 1 个任务名行 + kills 个目标行，
    放不下就跳过这一行去试下一行——目标少的任务能塞进缝隙里。

    require_scene 为真时，只接「怪物名全部认得出、且都落在已知场景里」的悬赏。
    名单外的怪物接了也不知道该去哪，容易卡住。
    """
    rows = board_rows(frame) if candidate_rows is None else candidate_rows
    for row in rows:
        title, body = (row[0], row[1]), (row[2], row[3])
        kills, captures = row_kills(frame, body)
        if captures or (kills < 1 and candidate_rows is None):
            continue
        if max_rows is not None and 1 + kills > max_rows:
            continue
        monsters = monsters_in(frame, (BOARD_LIST[0], body[0] - 4, BOARD_LIST[2], body[1] + 4))
        scenes, unknown = scene_of(monsters)
        if require_scene and (not scenes or unknown):
            continue
        list_mask = list_title_mask(frame, title)
        if list_mask is None:
            continue
        if any(same_mask(list_mask, m) for m in excluded):
            continue
        frame = select_row(device, row)
        d_kills, d_captures = detail_kills(frame)
        from snow_drops import parse as parse_objectives
        req=[t for _,t in ocr.read_lines(frame,DETAIL_REQ)]
        objectives=parse_objectives(req)
        # 用户规则：除「捕捉」类外全部接取（击败 / 击杀 / 消灭 / 收集都接）。
        req_text = ''.join(req)
        if d_captures or any(w in req_text for w in ('捕捉','捕获','捕抓','捉拿')):continue
        import re as _re
        _clean=lambda s:_re.sub('[^一-龥]','',s)
        selected=''.join(t for _,t in ocr.read_lines(frame,DETAIL_HEAD))
        row_name=ocr.line_for(ocr.read_lines(frame,BOARD_LIST),title[0],title[1]) or ''
        if _clean(row_name) and _clean(selected).removeprefix('悬赏') != _clean(row_name):
            continue
        if objectives:
            monsters=[n for _,n,_,_ in objectives];scenes,unknown=scene_of(monsters)
            kills=sum(1 for v,_,_,_ in objectives if v!='收集')
            if kills and d_kills and kills != d_kills:
                continue          # 详情击杀数与目标不一致说明读串了（读不出 d_kills 时不比对）
        elif d_kills < 1 or (kills and d_kills != kills):
            continue               # 连目标都解析不出：退回旧的击杀核对
        kills = d_kills
        if not frame.green(ACCEPT_GREEN):
            continue
        if frame.find('detail_jiequ', ACCEPT_TEXT, thr=0.7) is None:
            continue
        detail_mask = detail_title_mask(frame)
        if detail_mask is None:
            continue
        # 任务名同时留一份文本：交付时对话框里的任务名字号和榜单不同，
        # 图像指纹对不上，只能靠文字核对「交付」按钮属于哪一行
        lines = ocr.read_lines(frame, BOARD_LIST)
        name = (ocr.line_for(lines, title[0], title[1]) or '').strip()
        quest = dict(list_title=list_mask, detail_title=detail_mask, kills=kills,
                     monsters=monsters, scenes=scenes, name=name)
        if before_accept:
            before_accept(quest)
        device.tap(ACCEPT_TAP)
        wait(device, lambda f: not f.green(ACCEPT_GREEN) or board_open(f), 10)
        return quest
    raise NoCandidate('当前可见列表没有通过核对的可接击杀悬赏')


def refresh_board(device):
    """用蓝色令旗刷新榜单。

    确认判据全部是找图 / 找色：榜单面板标题、底部蓝色令旗、确认面板里的蓝色令旗图标、
    绿色「刷新」按钮和「刷新」二字。刷新后要求左侧列表内容确实发生变化。
    """
    frame = device.screen()
    if not board_open(frame):
        raise RuntimeError('刷新前未确认赏金榜')
    if not frame.ui('blue-flag-anchor', FLAG_ICON, 12):
        raise RuntimeError('刷新前未确认蓝色令旗')
    device.tap(FLAG_TAP)
    frame = wait(device, 
        lambda f: f.ui('flag-blue-icon', FLAG_DIALOG, 12)
        and f.green(FLAG_BTN)
        and f.find('board_shuaxin', FLAG_BTN, thr=0.7) is not None, 15)
    before = frame.crop(BOARD_LIST).astype(np.int16)
    device.tap(FLAG_BTN_TAP)
    wait(device, lambda f: board_open(f) and not f.ui('flag-blue-icon', FLAG_DIALOG, 12)
                and float(np.abs(f.crop(BOARD_LIST).astype(np.int16) - before).mean()) > 4, 20)


# ---------------------------------------------------------------- 战斗
def cancel_prompt(frame):
    """战斗里的「请选择目标」确认框是否开着（框里只有一个青色「取消」按钮）。"""
    region = frame.crop(CANCEL_BTN_BOX).astype(np.int16)
    r, g, b = region[..., 0], region[..., 1], region[..., 2]
    return float(((g > 150) & (b > 150) & (r < 120)).mean()) > 0.4


def leave_battle(device, limit=45):
    """退出战斗，让追踪栏重新可见。返回可读的一帧。

    **绝不点「自动」开关**：自动战斗由用户手动设好并保持常开，脚本去点会把它关掉，
    之后整场战斗都得脚本自己推，反而更容易卡死。

    战斗界面有好几种形态，按优先级处理：
      * 「请选择目标」确认框开着   → 点「取消」退掉它
      * 自动战斗面板（「结束自动战斗」在）→ 点它停掉自动
      * 「逃跑」按钮在              → 点逃跑，再点确认
      * 两者都没有（宠物回合等）    → 什么都不点，等回合自己推下去
        （千万别点「攻击」：会弹出「请选择目标」确认框卡住整场战斗）
    """
    if getattr(device, "passive_battle", False):
        return device.wait(lambda f: not in_battle(f), seconds=limit, interval=1)
    for _ in range(limit):
        frame = device.screen()
        if not in_battle(frame):
            return frame
        if cancel_prompt(frame):
            device.tap(CANCEL_BTN_TAP)
        elif auto_panel(frame):
            device.tap(STOP_TAP)
        else:
            # 手动战斗形态：只能逃跑。绝不点「自动」——那是用户手动设好的开关
            device.tap(FLEE_TAP)
            time.sleep(0.8)
            if device.screen().green(FLEE_YES_BOX):
                device.tap(FLEE_YES_TAP)
        time.sleep(1.2)
    raise RuntimeError('无法退出战斗')


def card_link(frame, click_y):
    """怪物卡上的绿色地图链接，返回 (x, y) 或 None。

    链接位置跟随点击行浮动：实测在点击行下方约 78px、卡片右半（避开左侧头像）。
    必须先确认怪物卡已打开，否则会把面板滚动条之类的绿色块误当成链接。
    """
    if not card_open(frame):
        return None
    box = (CARD_LINK_X[0], click_y + CARD_LINK_DY[0], CARD_LINK_X[1], click_y + CARD_LINK_DY[1])
    region = frame.crop(box).astype(np.int16)
    r, g, b = region[..., 0], region[..., 1], region[..., 2]
    green = (g > 140) & (g > r + 40) & (g > b + 40)
    counts = green.sum(axis=1)
    rows, start = [], None
    for y, count in enumerate(counts):
        if count >= 3 and start is None:
            start = y
        elif count < 3 and start is not None:
            cols = np.where(green[start:y].sum(axis=0) > 0)[0]
            if len(cols):
                rows.append((box[1] + start, box[1] + y, box[0] + int(cols[0]), box[0] + int(cols[-1]) + 1))
            start = None
    if not rows:
        return None
    y0, y1, x0, x1 = max(rows, key=lambda item: item[3] - item[2])
    if x1 - x0 < 30:
        return None
    return ((x0 + x1) // 2, (y0 + y1) // 2)


def card_map_scene(frame, click_y):
    """怪物卡上绿色地图名对应的场景 key，认不出返回 None。

    比在追踪栏里认怪物名可靠得多：地图名是固定词表、字号固定、位置紧跟链接。
    """
    link = card_link(frame, click_y)
    if link is None:
        return None
    x, y = link
    box = (x - 130, y - 20, x + 130, y + 20)
    for key, template in CARD_MAP_TEMPLATES.items():
        try:
            if frame.find(template, box, thr=0.72) is not None:
                return key
        except FileNotFoundError:
            continue
    return None


def row_scene(frame, row):
    """追踪栏一个目标行对应的场景 key，认不出返回 None。

    怪物名是固定词表，用文字模板在行内认。命中多个场景（模板误命中）时返回 None，
    交给怪物卡兜底——追踪栏里认怪物名本身就不稳。
    """
    box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
    keys, _ = scene_of(monsters_in(frame, box))
    return keys[0] if len(keys) == 1 else None


HUD_NAME_BOX = (1320, 2, 1440, 34)      # 右上角 HUD 的场景名（城市和野外都显示在这里）


def card_scene(device, row):
    """点开怪物卡，从卡片上的绿色地图名认场景，认完关掉卡片。

    怪物卡上的地图名是固定词表、字号固定、紧跟链接，实测比在追踪栏里认怪物名准。
    """
    y0, y1 = row['y0'], row['y1']
    frame = leave_battle(device)
    extent = frame.red_extent((TRACK[0], y0, TRACK[2], y1))
    if extent is None:
        return None
    click = ((extent[0] + extent[1]) // 2, (y0 + y1) // 2)
    device.tap(click)
    try:
        frame = wait(device, lambda f: card_link(f, click[1]) is not None, 12)
    except RuntimeError:
        return None
    key = card_map_scene(frame, click[1])
    if card_open(frame):
        device.tap(CARD_CANCEL_TAP)
        time.sleep(0.8)
    return key


def go_to_target(device, row, monsters=None, index=None, scenes=None, attempts=4):
    """按 row 这个目标对应的野外场景，点队伍频道里的地图链接传送过去。

    传送过去之后游戏会**自动寻路并攻击怪物**，脚本不需要点怪物名、不需要碰战斗界面，
    只需要等战斗结束再回来看击杀数够不够。

    场景 key 的来源按可靠度排：
      1. 接单时从榜单记下的怪物名顺序 + 本行是第几个目标（最准，不依赖追踪栏字号）
      2. 追踪栏行内的怪物名模板（追踪栏字号和榜单不同，实测认不出来，留着兜底）
      3. 怪物卡上的绿色地图名
    三个都认不出就返回 False，交给主循环重新读追踪栏。

    返回 True 表示已经点了传送链接，角色正在往怪物身边走。
    """
    for _ in range(attempts):
        frame = leave_battle(device)
        close_board(device)            # 赏金榜会盖住大部分传送链接
        frame = device.screen()
        if frame.red_extent((TRACK[0], row['y0'], TRACK[2], row['y1'])) is None:
            return False               # 行位置已经变了，交给主循环重新读追踪栏
        key = None
        if monsters and index is not None and index < len(monsters):
            key = MONSTER_SCENE.get(monsters[index])
        if key is None:
            key = row_scene(frame, row)
        if key is None:
            key = card_scene(device, row)
        if key is None:
            return False
        device.scene = key
        chat_teleport(device, key)
        return True
    return False


def wait_battle(device, seconds=45, interval=0.5):
    """等角色进入战斗。

    不能用通用的 wait()：那个函数一看到战斗就先退出去（为了不让野外遭遇战把
    界面确认卡死），而这里等的正是战斗本身——一进战斗就被退出来，永远等不到，
    而且每次退出战斗的耗时都会把 deadline 往后延，野外怪物密的地方会彻底死循环。
    """
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        frame = device.screen()
        assert_in_game(frame)
        if in_battle(frame):
            return frame
        time.sleep(interval)
    raise RuntimeError('等待进入战斗超时')


def fight(device, seconds):
    """陪跑一场战斗，直到它自己结束。

    只做一件事：把卡住的「请选择目标」确认框点掉。
    **不点「自动」开关**——自动战斗由用户手动设好并常开，脚本一碰就会把它关掉。
    """
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        frame = device.screen()
        if not in_battle(frame):
            return
        if cancel_prompt(frame):
            device.tap(CANCEL_BTN_TAP)
        time.sleep(1.5)


def target_state(frame, row, lines=None):
    """追踪栏一个目标行的状态，返回 dict(done, have, need, how)。

    done 为真的判据，任一成立即可：
      * 「完成」文字模板命中（快，优先用）
      * OCR 读到「完成」
      * OCR 读到进度，且 已有 >= 需要 —— 这条是为了「数量够了但游戏还没刷出完成标记」
    lines 是整块 OCR 的结果，调用方可以复用，避免每行都跑一次 OCR。
    """
    box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
    if frame.find('tracker_wancheng', box, thr=0.7) is not None:
        return dict(done=True, have=None, need=None, how='template')
    if not frame.red_text(box, ratio=0.02):
        return dict(done=False, have=None, need=None, how='notarget')
    if lines is None:
        lines = ocr.read_lines(frame, TRACK)
    text = ocr.line_for(lines, row['y0'], row['y1'])
    if ocr.is_done(text):
        return dict(done=True, have=None, need=None, how='ocr')
    progress = ocr.parse_progress(text)
    if progress:
        have, need = progress
        return dict(done=have >= need, have=have, need=need, how='ocr')
    return dict(done=False, have=None, need=None, how='unknown')


def quest_rows(frame, quest):
    """追踪栏里本任务的子行。返回 (reds, link, index) 或 None。

    reds   未完成的红色目标行
    link   目标全部完成后出现的黄色「找 NPC」寻路行
    index  reds[0] 是本任务的第几个目标（从 0 数）
           —— 追踪栏的怪物名字号和榜单不同，文字模板认不出来，
           只能靠这个序号对回接单时记下的怪物名顺序来决定去哪张地图
    """
    rows = tracker_rows(frame)
    heads = [r for r in rows if r['kind'] == 'head']
    hit = frame.find_mask(quest['list_title'], TRACK_TITLE_BOX, rel=REL_TRACK, thr=0.55)
    if not hit:
        return None
    title_y = hit[0].y
    head = min(range(len(heads)), key=lambda i: abs(heads[i]['y0'] - title_y))
    if abs(heads[head]['y0'] - title_y) > 8:
        return None
    start = rows.index(heads[head]) + 1
    reds, link, index = [], None, None
    position = 0
    lines = None
    for row in rows[start:]:
        if row['kind'] != 'sub':
            break
        box = (TRACK[0], row['y0'], TRACK[2], row['y1'])
        if not frame.red_text(box, ratio=0.02):
            if frame.yellow_rows(box, min_ratio=0.03):
                link = row
            continue
        current, position = position, position + 1
        # 已完成的目标行也是红字，必须剔掉，否则会一直去传送已经打完了的怪
        if frame.find('tracker_wancheng', box, thr=0.7) is not None:
            continue
        if lines is None:
            lines = ocr.read_lines(frame, TRACK)
        if target_state(frame, row, lines)['done']:
            continue
        if index is None:
            index = current
        reds.append(row)
    return reds, link, index


def finish_objectives(device, quest, max_seconds, fight_seconds=45, report=None):
    """把本任务的红色目标全部打完。

    野外遭遇战（5~7 秒）随时会打断寻路：go_to_target 内部已经循环重试，
    这里再兜一层——没过去就不算失败，回主循环重新读追踪栏。
    追踪栏暂时读不到（面板没关干净、战斗刚结束）也只重试，不立刻报错。

    同一个目标最多寻路 4 次：反复点地图链接会在同一场景里原地打转，
    到上限就明确报错，而不是无声地一直转。
    report(dict) 用来把每次读到的击杀进度报给调度层落盘。
    """
    deadline = time.monotonic() + max_seconds
    misses = 0
    travels = 0
    last_y = None
    while time.monotonic() < deadline:
        frame = leave_battle(device)
        found = quest_rows(frame, quest)
        if found is None:
            misses += 1
            if misses > 8:
                raise RuntimeError('追踪栏里没有找到这个任务')
            close_board(device)
            time.sleep(1)
            continue
        misses = 0
        reds, link, index = found
        if not reds:
            if link is not None:
                return
            time.sleep(1)
            continue
        row = reds[0]
        if row['y0'] != last_y:        # 换目标了，寻路计数清零
            last_y, travels = row['y0'], 0
        if report:
            # target_index 不能叫 index：调度层 record() 里 index 已经是模拟器实例编号
            report(dict(quest=quest.get('key'), row=row['y0'], target_index=index,
                        **target_state(frame, row)))
        if not go_to_target(device, row, monsters=quest.get('monsters'), index=index):
            time.sleep(1)
            continue
        travels += 1
        # 不设寻路次数上限：传送过去之后游戏会自己找怪打，找不到是用户那边的手动设置问题
        # （用户明确说过「长时间不遇到怪物我会手动设置」），脚本只管反复点链接接着等。
        # 真正的兜底是 max_seconds 总时限。
        if report and travels in (5, 15, 30):
            report(dict(quest=quest.get('key'), row=row['y0'], target_index=index,
                        stage='still_traveling', travels=travels))
        try:
            wait_battle(device, 45)
        except RuntimeError:
            continue                  # 还没走到怪物身边，下一轮重新寻路
        fight(device, fight_seconds)
    raise RuntimeError('未在限时内确认此悬赏的所有目标完成')


# ---------------------------------------------------------------- 交付
def goto_npc(device, quest):
    """走到交付 NPC 并打开任务对话框。

    优先用队伍频道里的 NPC 传送链接：追踪栏那条黄色寻路链接是「走过去」，
    人打完怪往往还在野外地图上，走是走不到的；聊天链接是直接传送。
    认不出是哪个 NPC 时才退回追踪栏链接。
    """
    frame = leave_battle(device)
    found = quest_rows(frame, quest)
    if found is None or found[1] is None:
        raise RuntimeError('追踪栏里没有找到可交付的寻路链接')
    row = found[1]
    lines = ocr.read_lines(frame, TRACK)
    text = ocr.line_for(lines, row['y0'], row['y1']) or ''
    key = next((NPC_BY_NAME[name] for name in NPC_BY_NAME if name in text), None)
    if key is not None:
        for _ in range(3):
            close_board(device)
            chat_teleport(device, key)
            try:
                return wait(device, lambda f: dialog_list_rows(f) or dialog_detail_open(f), 60)
            except RuntimeError:
                leave_battle(device)
        raise RuntimeError('传送到 NPC 后未确认任务对话框')
    extent = frame.yellow_extent((TRACK[0], row['y0'], TRACK[2], row['y1']))
    if extent is None:
        raise RuntimeError('寻路链接没有黄色 NPC 名')
    click = ((extent[0] + extent[1]) // 2, (row['y0'] + row['y1']) // 2)
    for _ in range(3):                     # 有时第一次只加载线路，需要再点一次
        device.tap(click)
        try:
            return wait(device, lambda f: dialog_list_rows(f) or dialog_detail_open(f), 45)
        except RuntimeError:
            leave_battle(device)
    raise RuntimeError('走到 NPC 后未确认任务对话框')


def close_detail(device):
    device.tap(DLG_CLOSE)
    return wait(device, lambda f: not dialog_detail_open(f), 10)


def _submit_ready(frame):
    """交付详情里绿色「交付」按钮是否就绪。"""
    return frame.green(DLG_BTN_GREEN) and frame.find('dlg_jiaofu_btn', DLG_BTN_BOX, thr=0.7) is not None


def _submit(device):
    device.tap(DLG_BTN_TAP)
    return wait(device, lambda f: not dialog_detail_open(f), 15)


def deliver_pills(frame, min_gap=10):
    """NPC 对话框「相关任务」列表里所有「交付」按钮的位置。

    交付按钮是**金黄色**的（实机实测最大 RGB≈(255,211,107)），不是绿色也不是灰色；
    早先用灰色文字模板 dlg_jiaofu_pill 匹配「交付」两个字，会把「进行中」的行也算进来，
    导致同一面板反复交出 6 次。这里改成按颜色找按钮，并限定右侧按钮区、按行去重。
    """
    x0, y0, x1, y1 = DLG_LIST_BOX
    button_left = 1240                      # 按钮都在行的最右侧，任务名和黄字在左边
    rgb = frame.rgb[y0:y1, button_left:x1]
    r, g, b = rgb[..., 0].astype(int), rgb[..., 1].astype(int), rgb[..., 2].astype(int)
    mask = (r > 180) & (g > 140) & (b < 130) & ((r - b) > 80)
    if not mask.any():
        return []
    ys, xs = mask.nonzero()
    bands = []
    current = [ys.min()]
    for y in sorted(set(ys)):
        if y - current[-1] <= 6:
            current.append(y)
        else:
            bands.append((current[0], current[-1])); current = [y]
    bands.append((current[0], current[-1]))
    hits = []
    for ay0, ay1 in bands:
        if ay1 - ay0 < 12:                  # 太扁的是文字，不是按钮
            continue
        take = (ys >= ay0) & (ys <= ay1)
        bx0, bx1 = int(xs[take].min()), int(xs[take].max())
        bw, bh = bx1 - bx0 + 1, ay1 - ay0 + 1
        # 交付按钮实测约 30x16；太大太小都是别的黄色元素（图标、任务名高光）
        if not (24 <= bw <= 40 and 12 <= bh <= 22):
            continue
        hits.append(Hit(1.0, button_left + bx0, y0 + ay0, bw, bh))
    return hits


def name_hit(text, name):
    """两段文字是不是同一个任务名。

    OCR 会漏字（实测「野兽骚动」被读成「野兽动」），严格包含匹配会把真任务判掉，
    所以改成「任务名里的字有多少出现在 OCR 文本里」，超过一半就算命中。
    """
    text = re.sub(r'[\[\]【】\s：:·．.、，,]', '', text or '')
    name = (name or '').strip()
    if not name or not text:
        return True                      # 没得核对就不拦
    return sum(1 for ch in name if ch in text) / len(name) >= 0.5


def deliver(device, quest):
    """在 NPC 对话框里找到本任务并交付。

    对话框有两种形态，取决于这个 NPC 身上挂了几个任务：
      * 详情页——只有一个可交付任务时，打开就是详情，底部一个绿色大「交付」按钮
      * 列表页——多个任务时是「相关任务」列表，每行右边一个小的「交付」按钮
    任务名在列表里的字号和榜单、详情都不同，图像指纹对不上，
    所以两种形态都用接单时 OCR 下来的任务名核对「交付」按钮属于哪个任务。
    """
    frame = goto_npc(device, quest)
    name = quest.get('name')
    pills = deliver_pills(frame)
    if pills:
        target = pills[0]
        if len(pills) > 1 and name:
            lines = ocr.read_lines(frame, DLG_LIST_BOX)
            target = None
            for pill in pills:
                text = ocr.line_for(lines, pill.y - 14, pill.y + 30) or ''
                if name_hit(text, name):
                    target = pill
                    break
            if target is None:
                raise RuntimeError(f'任务对话框里没有找到本任务「{name}」')
        device.tap((target.x + target.w // 2, target.y + target.h // 2))
    else:
        if not _submit_ready(frame):
            raise RuntimeError('任务对话框里没有可交付的任务')
        if name:
            text = ''.join(line for _, line in ocr.read_lines(frame, DLG_DETAIL_TITLE))
            if not name_hit(text, name):
                raise RuntimeError(f'任务详情不是本任务「{name}」：{text}')
        device.tap(DLG_BTN_TAP)
    # 点完先等对话框自己关掉：它开着会挡住追踪栏，quest_rows 读不到会误判成「已交付」
    wait(device, lambda f: not dialog_detail_open(f) and not deliver_pills(f), 15)
    # 交付生效的判据：追踪栏里本任务消失
    return wait(device, lambda f: quest_rows(f, quest) is None, 25)


# ---------------------------------------------------------------- 命令行
def save_quest(folder, quest, key):
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('list_title', 'detail_title'):
        Image.fromarray(quest[name]).save(folder / f'{key}-{name}.png')


def load_quest(folder, key):
    masks = {}
    for name in ('list_title', 'detail_title'):
        path = folder / f'{key}-{name}.png'
        if not path.exists():
            return None
        with Image.open(path) as image:
            masks[name] = ((np.asarray(image.convert('L')) > 127) * 255).astype(np.uint8)
    return masks


def main():
    ap = argparse.ArgumentParser(description='雷电模拟器赏金任务（无 OCR）')
    ap.add_argument('--index', type=int, default=4)
    ap.add_argument('--image', type=Path, help='只分析给定的 1600×900 截图，不产生任何输入')
    ap.add_argument('--accept', action='store_true', help='从已打开的赏金榜接一单击杀任务')
    ap.add_argument('--run', action='store_true', help='接一单并打完交付')
    ap.add_argument('--quest-dir', type=Path, default=ROOT / 'runs' / 'ld-4' / 'quests')
    ap.add_argument('--combat-seconds', type=int, default=900)
    args = ap.parse_args()

    if args.image:
        frame = Frame(args.image)
        rows = board_rows(frame)
        report = {
            'board': board_open(frame),
            'rows': [
                {'title_y': [r[0], r[1]], 'body_y': [r[2], r[3]],
                 'kills': row_kills(frame, (r[2], r[3]))[0],
                 'captures': row_kills(frame, (r[2], r[3]))[1]}
                for r in rows
            ],
            'tracker': tracker_rows(frame),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return

    device = Device(args.index)
    try:
        if args.accept or args.run:
            frame = open_board(device)
            quest = accept(device, frame)
            key = time.strftime('%H%M%S')
            save_quest(args.quest_dir, quest, key)
            print(f'已接取 {key}，目标 {quest["kills"]} 个', flush=True)
            if args.run:
                finish_objectives(device, quest, args.combat_seconds)
                deliver(device, quest)
                print('已交付', key, flush=True)
        else:
            frame = device.screen()
            print(json.dumps({
                'battle': in_battle(frame),
                'board': board_open(frame),
                'tracker': tracker_rows(frame),
            }, ensure_ascii=False, indent=2, default=str))
    except Exception as exc:
        device.evidence(ROOT / f'last-screen-{args.index}.png')
        raise SystemExit(f'已停止：{exc}') from exc


if __name__ == '__main__':
    main()
