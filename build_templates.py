"""模板库构建：从已采集的截图里裁出文字掩码模板和界面模板。

每个模板都记录来源截图、裁剪框和亮度阈值，便于复核与重建。
用法：python build_templates.py            # 重建全部
      python build_templates.py --sheet    # 重建并输出校验拼图 probe/sheet-word.png
"""
import argparse

import numpy as np
from PIL import Image

from vision import ROOT, UI_DIR, WORD_DIR

# 名称 -> (来源截图, (x0, y0, x1, y1), 亮度阈值)
WORDS = {
    # ---- 赏金榜左侧列表（正文字号，阈值 150）----
    'list_jibai':        ('probe/live-4.png', (330, 207, 361, 223), 150),   # 击败
    'list_buzhuo':       ('probe/live-4.png', (329, 342, 362, 359), 150),   # 捕捉
    # 怪物名（可选，用于交叉校验，不作为路由依据）
    'list_hudie':        ('probe/live-4.png', (368, 207, 399, 223), 150),   # 蝴蝶
    'list_yaoyazhizhu':  ('probe/live-4.png', (492, 207, 556, 223), 150),   # 獠牙之主
    'list_jufengshenzi': ('probe/live-4.png', (369, 275, 432, 290), 150),   # 巨峰神子
    'list_famuyuanren':  ('probe/live-4.png', (367, 342, 431, 359), 150),   # 伐木猿人
    'list_jiulidanfeng': ('probe/live-4.png', (367, 545, 432, 562), 150),   # 九里弹蜂
    'list_maoxianxueshu': ('probe/live-4.png', (526, 545, 589, 562), 150),  # 冒险雪鼠
    'list_guangwuhuandie': ('probe/live-4.png', (367, 410, 432, 426), 150), # 光舞幻蝶
    'list_shisheguicao': ('bounty50-round3.png', (367, 342, 431, 358), 150),  # 蚀志鬼草
    'list_cangyinglao':  ('bounty50-round3.png', (632, 207, 679, 223), 150),  # 苍蝇老（半截，备用）
    # ---- 2026-12-07 从 probe/now-5.png 补齐 ----
    'list_mabulaohu':     ('probe/now-5.png', (524, 201, 588, 218), 150),   # 麻布老虎
    'list_yemourou':      ('probe/now-5.png', (329, 269, 377, 285), 150),   # 野猪肉
    'list_famuaiaren':    ('probe/now-5.png', (367, 337, 431, 353), 150),   # 伐木矮人
    'list_fennuzhiwang':  ('probe/now-5.png', (367, 472, 431, 488), 150),   # 愤怒之王
    'list_cangyinglaohu': ('probe/now-5.png', (367, 540, 431, 556), 150),   # 苍蝇老虎（完整）
    'list_lannuxueshou':  ('probe/now-5.png', (525, 540, 588, 556), 150),   # 蓝怒雪兽

    # ---- 悬赏详情面板（大字号）----
    'detail_xuanshang':  ('probe/live-4.png', (816, 174, 868, 199), 150),   # 【悬赏】
    'detail_miaoshu':    ('probe/live-4.png', (815, 214, 893, 235), 150),   # 任务描述
    'detail_yaoqiu':     ('probe/live-4.png', (815, 498, 893, 520), 150),   # 任务要求
    'detail_jibai':      ('probe/live-4.png', (831, 547, 866, 570), 150),   # 击败（任务要求行）
    'detail_buzhuo':     ('probe/live-5.png', (832, 547, 866, 570), 150),   # 捕捉（任务要求行）
    'detail_npc_dongxuan': ('probe/live-4.png', (925, 595, 1051, 618), 150),  # 东玄守卫队长（黄字）
    'detail_city_dongxuan': ('probe/live-4.png', (1061, 595, 1134, 618), 150),  # 东玄城（绿字）
    'detail_jiequ':      ('probe/live-4.png', (1145, 730, 1211, 752), 230),  # 接取任务（绿底白字）
    'detail_yijie':      ('probe/live-4.png', (816, 730, 960, 752), 150),   # 已接 0 / 25 个任务
    'detail_dianji':     ('probe/live-3.png', (909, 428, 1195, 451), 150),   # 点击任务查看，或点击令旗刷新

    # ---- 任务追踪栏 ----
    'tracker_wancheng':  ('probe/live-13.png', (1434, 303, 1482, 321), 150),  # 完成
    'tracker_zhao':      ('probe/live-13.png', (1350, 371, 1370, 391), 150),  # 找

    # ---- 守卫队长/NPC 任务对话框 ----
    'dlg_npctask':       ('probe/live-33.png', (843, 125, 920, 144), 150),   # NPC任务（详情态标题）
    'dlg_jiaofu_pill':   ('probe/live-32.png', (1304, 686, 1338, 702), 150),  # 交付（列表里的黄色按钮）
    'dlg_jiaofu_btn':    ('probe/live-33.png', (485, 655, 535, 690), 235),   # 交付（详情里的绿色按钮）

    # ---- 令旗刷新确认面板 ----
    'board_shuaxin':     ('probe/flag-1.png', (1158, 725, 1200, 750), 200),  # 刷新（绿底白字）

    # ---- 世界地图 ----
    'world_dongxuan':    ('probe/nav-4.png', (1196, 86, 1272, 116), 150),    # 东玄城（城市信息面板标题）

    # ---- 怪物卡上的绿色地图名（判断要不要传送）----
    'card_yufeng':       ('probe/live-8.png', (1236, 354, 1294, 371), 150),   # [玉蜂林]
    'card_bingshi':      ('probe/live-9.png', (1228, 389, 1302, 406), 150),   # [冰石雪原]

    # ---- 右上角 HUD 地图名（场景判断）----
    'scene_yufeng':      ('probe/now-7.png', (1359, 11, 1414, 30), 150),     # 玉蜂林

    # ---- 队伍频道里的传送链接（地图链接绿色、NPC 链接黄色，点击即传送）----
    # 版面来自 bounty.chat_setup()：清空日志后按 CHAT_MESSAGES 顺序发 4 条消息，
    # 每条消息只占一行，所以这 12 个框在「刚发完」那一刻的位置是固定的。
    'link_dongxuan':     ('probe/tp-setup4.png', (212, 679, 285, 701), 150),  # [东玄城]
    'link_jingling':     ('probe/tp-setup4.png', (289, 679, 362, 701), 150),  # [精灵城]
    'link_xianduola':    ('probe/tp-setup4.png', (366, 679, 460, 701), 150),  # [仙朵拉城]
    'link_yufeng':       ('probe/tp-setup4.png', (463, 679, 537, 701), 150),  # [玉蜂林]
    'link_bingshi':      ('probe/tp-setup4.png', (540, 679, 634, 701), 150),  # [冰石雪原]
    'link_yunlu':        ('probe/tp-setup4.png', (212, 710, 305, 731), 150),  # [云麓山脉]
    'link_board':        ('probe/tp-setup4.png', (212, 739, 349, 761), 150),  # [悬赏任务领取处]
    'link_npc_dongxuan': ('probe/tp-setup4.png', (353, 739, 487, 761), 150),  # [东玄守卫队长]
    'link_npc_xianduola': ('probe/tp-setup4.png', (490, 739, 637, 761), 150), # [仙朵拉守卫队长]
    'link_npc_jingling': ('probe/tp-setup4.png', (212, 768, 326, 791), 150),  # [精灵治安官]
    'link_npc_zahuo':    ('probe/tp-setup4.png', (329, 768, 443, 791), 150),  # [杂货店老板]
    'link_npc_jiudian':  ('probe/tp-setup4.png', (447, 768, 541, 791), 150),  # [酒店老板]
}

# 界面 RGB 模板：名称 -> (来源截图, 裁剪框)
UIS = {
    'board-title': ('bounty50-round3.png', (755, 103, 846, 127)),
    # 战斗信息图标（放大镜）——任何战斗状态下都存在，位置稳定
    'battle-info': ('probe/live-11.png', (1515, 350, 1565, 400)),
    'blue-flag-anchor': ('probe/live-3.png', (550, 682, 610, 724)),      # 榜单底部的蓝色令旗
    'flag-blue-icon':   ('probe/flag-1.png', (815, 167, 886, 237)),      # 刷新确认面板里的蓝色令旗
    # 地图导航
    'east-hud-title':   ('probe/nav-5.png', (1352, 5, 1420, 35)),        # HUD 城市名：东玄城
    'east-map-title':   ('probe/nav-6.png', (766, 57, 834, 84)),         # 城市地图标题：东玄城
    'world-map-button': ('probe/citymap-3.png', (1400, 591, 1497, 630)), # 城市地图里的「世界地图」按钮
    'world-map-logo':   ('probe/nav-3.png', (250, 70, 440, 220)),        # 世界地图左上角 logo
    'map-close':        ('probe/nav-7.png', (1484, 56, 1522, 94)),       # 地图面板关闭按钮
    'board-map-anchor': ('probe/nav-7.png', (1145, 661, 1375, 711)),     # 选中的「悬赏任务领取处」条目
    # 场景里的告示板本体（角色站在告示板旁时，地图标记会被人物标记盖住）
    'board-scene':      ('probe/now-3.png', (670, 195, 870, 300)),
    # 角色选择界面的「进入游戏」按钮（游戏掉线时整屏是亮的，会把追踪栏识别成 14 行）
    'char-select':      ('probe/fail-2.png', (550, 718, 630, 742)),
    # 聊天频道面板（会挡住场景和点击区）
    'chat-panel':       ('probe/now-7.png', (37, 260, 133, 278)),
    # 聊天面板上的按钮：面板长度会变，运行时一律用 locate() 找图定位，不用固定坐标
    'chat-gear':        ('probe/chat-1.png', (669, 614, 708, 651)),    # 齿轮：打开「查看频道」
    'chat-expand':      ('probe/chat-1.png', (532, 615, 567, 650)),    # 向上箭头：切换聊天长度
    'chat-send':        ('probe/chat-1.png', (620, 825, 708, 883)),    # 发送
    'chat-team-btn':    ('probe/now-7.png', (438, 456, 566, 513)),     # 「发送到」里的队伍按钮
}


def build(sheet=False):
    WORD_DIR.mkdir(parents=True, exist_ok=True)
    UI_DIR.mkdir(parents=True, exist_ok=True)
    cache = {}
    made = []
    index = {}
    for name, (src, box, thr) in WORDS.items():
        if src not in cache:
            cache[src] = np.asarray(Image.open(ROOT / src).convert('RGB'))
        x0, y0, x1, y1 = box
        region = cache[src][y0:y1, x0:x1]
        mask = region.max(axis=2) > thr
        Image.fromarray((mask * 255).astype(np.uint8)).save(WORD_DIR / f'{name}.png')
        made.append((name, mask))
        index[name] = thr
    (WORD_DIR / 'index.json').write_text(
        __import__('json').dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    for name, (src, box) in UIS.items():
        if src not in cache:
            cache[src] = np.asarray(Image.open(ROOT / src).convert('RGB'))
        x0, y0, x1, y1 = box
        Image.fromarray(cache[src][y0:y1, x0:x1]).save(UI_DIR / f'{name}.png')
    print(f'文字模板 {len(WORDS)} 个，界面模板 {len(UIS)} 个')
    if sheet:
        make_sheet(made)


def make_sheet(made):
    """把每个文字模板放大 3 倍拼成一张图，方便人工核对字形。"""
    scale, pad, cols = 3, 8, 4
    cells = []
    for name, mask in made:
        h, w = mask.shape
        cell = Image.fromarray(mask).resize((w * scale, h * scale), Image.Resampling.NEAREST)
        canvas = Image.new('L', (max(cell.width, 90) + pad * 2, cell.height + pad * 2), 40)
        canvas.paste(cell, (pad, pad))
        cells.append((name, canvas))
    rows = (len(cells) + cols - 1) // cols
    cw = max(c.width for _, c in cells) + 12
    ch = max(c.height for _, c in cells) + 12
    sheet = Image.new('L', (cols * cw, rows * ch), 70)
    for i, (_, cell) in enumerate(cells):
        sheet.paste(cell, ((i % cols) * cw + 6, (i // cols) * ch + 6))
    out = ROOT / 'probe' / 'sheet-word.png'
    sheet.save(out)
    print('校验拼图', out, sheet.size)
    for i, (name, _) in enumerate(cells):
        print(f'  第{i//cols+1}行第{i%cols+1}列 = {name}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheet', action='store_true')
    build(ap.parse_args().sheet)
