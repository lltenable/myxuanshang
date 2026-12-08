"""只测「接取」：打开赏金榜 → 筛选候选 → 接单 → 对比榜单行数。不做战斗、不做交付。

用法：
    .venv\\Scripts\\python.exe diag_accept_only.py         # 接 1 单
    .venv\\Scripts\\python.exe diag_accept_only.py 3       # 连接 3 单
"""
import sys
import time

import bounty
import tracker_board as tb


def main(count: int = 1) -> int:
    device = bounty.Device(4)
    accepted = 0
    # 队伍链接不在时开榜会失败，先确保链接齐（这一步失败会直接报出来）
    try:
        bounty.chat_ready(device)
    except RuntimeError as exc:
        print("链接准备失败：", exc)
        return 2
    for i in range(count):
        frame = bounty.open_board(device)
        before = len(bounty.board_rows(frame))
        entries, eligible, skipped = tb._eligible_rows(frame)
        print(f"\n[{i+1}] 榜单 {before} 行 / 候选 {len(eligible)} / 跳过 {skipped}")
        for row in entries:
            text = [t for y, t in tb.ocr.read_lines(frame, bounty.BOARD_LIST) if row[0] - 6 <= y <= row[3] + 6]
            mark = "候选" if row in eligible else "  跳过"
            print(f"     {mark} {row} {text}")
        if not eligible:
            print("  没有候选行 → 不接")
            bounty.close_board(device)
            break
        try:
            quest = bounty.accept(device, frame, candidate_rows=eligible)
        except bounty.NoCandidate as exc:
            print("  accept 拒绝：", exc)
            bounty.close_board(device)
            break
        time.sleep(1.5)
        after = len(bounty.board_rows(device.screen()))
        verdict = "接到（行数减少）" if after < before else "行数未变 → 视为接满"
        print(f"  接到 {quest.get('name')!r} kills={quest.get('kills')} scenes={quest.get('scenes')}")
        print(f"  榜单 {before} → {after}  {verdict}")
        accepted += 1
        if after >= before:
            bounty.close_board(device)
            break
    bounty.close_board(device)
    print(f"\n本次成功接取 {accepted} 单")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1))
