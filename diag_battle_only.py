"""只测「战斗」：传送到指定场景 → 确认落地 → 采样追踪栏进度，看数字是否在涨。

不接单、不交付，只验证「去了能打、进度会动」。

用法：
    .venv\\Scripts\\python.exe diag_battle_only.py              # 默认玉蜂林，采样 60 秒
    .venv\\Scripts\\python.exe diag_battle_only.py bingshi 90
"""
import sys
import time

import bounty
import tracker_reader as reader
import tracker_run as tr


def main(scene: str = "yufeng", seconds: int = 60) -> int:
    dev = tr.BountyDevice(4)
    frame = dev.device.screen()
    print("当前场景:", dev.read_scene(frame), "战斗:", tr.in_battle(frame))
    if bounty.chat_spot(frame, scene) is None:
        print(f"聊天里没有 {scene} 链接：先跑 diag_new_npc.py 或 chat_ready")
        return 2
    print(f"传送 → {scene}")
    dev.travel(scene)
    landed = dev.wait_field(scene)
    print("落地确认:", landed, "现在在:", dev.read_scene(dev.device.screen()))
    seen = {}
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        frame = dev.device.screen()
        if tr.in_battle(frame):
            print("  [战斗帧] 跳过判断")
            time.sleep(3)
            continue
        rows = reader.scan(frame)
        if not rows:
            time.sleep(3)
            continue
        for row in rows:
            for obj in row.get("objectives") or []:
                p = obj.get("progress") or {}
                key = (row.get("name"), obj.get("monster"), obj.get("scene"))
                cur = (p.get("current"), p.get("total"), obj.get("status"))
                if seen.get(key) != cur:
                    seen[key] = cur
                    print(f"  {key[0]} / {key[1]} @{key[2]} → {cur}")
        time.sleep(5)
    moved = [k for k, v in seen.items() if v[0] not in (None, 0)]
    print(f"\n采样 {seconds}s：{len(seen)} 个目标，{len(moved)} 个读到非零进度")
    for k in moved:
        print(f"  {k} → {seen[k]}")
    return 0 if moved else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "yufeng",
                           int(sys.argv[2]) if len(sys.argv) > 2 else 60))
