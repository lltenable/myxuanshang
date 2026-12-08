"""实机校准首饰店老板（npc_shoushi / 519 / 仙朵拉城）的传送链接。

用法：
    .venv\\Scripts\\python.exe diag_new_npc.py                # 实机：先补齐队伍频道链接再检查
    .venv\\Scripts\\python.exe diag_new_npc.py runs\\x.png     # 离线：只看一张已有截图

校准四步（做完把 npc_shoushi 从 bounty.CHAT_LINK_UNREADY 里删掉）：
    1. 在日志区里确认「首饰店老板」渲染成了可点的黄色链接，并记下它所在的 y；
    2. 按该像素位置裁模板存成 templates/word/link_npc_shoushi.png；
    3. 量出链接中心的 (x, y) 填进 bounty.CHAT_LINK_SPOTS['npc_shoushi']；
    4. 从 CHAT_LINK_UNREADY 移除，跑 selftest.py 确认 104/104 仍通过。
"""
import sys

import bounty
import ocr
from vision import Frame


def main(image=None):
    if image:
        frame = Frame(image)
    else:
        device = bounty.Device(4)
        frame = bounty.chat_ready(device)

    print('chat_visible', bounty.chat_visible(frame), 'chat_tall', bounty.chat_tall(frame))
    print('--- 日志区文本 ---')
    for y, text in ocr.read_lines(frame, bounty.CHAT_LOG_BOX):
        print(f'  y={int(y):<4} {text!r}')
    print('--- 链接命中 ---')
    for key in bounty.CHAT_LINKS:
        hit = bounty.chat_link_hit(frame, key)
        if key in bounty.CHAT_LINK_UNREADY:
            state = '未校准（不参与齐全校验）'
        else:
            state = '命中' if hit else '缺失'
        print(f'  {key:16} {state}')
    print('--- 校准清单 ---')
    print('1. 确认「首饰店老板」出现的行 y；2. 裁 templates/word/link_npc_shoushi.png')
    print('3. 量链接中心 (x, y) 填进 CHAT_LINK_SPOTS["npc_shoushi"]；4. 从 CHAT_LINK_UNREADY 移除')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
