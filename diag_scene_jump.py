"""只验证双场景跳转：读追踪栏判决策，命中就真的执行传送，并回报落地结果。

不接单、不交付、不重发聊天链接（只点已经存在的队伍链接）。

用法：
    .venv\\Scripts\\python.exe diag_scene_jump.py         # 最多 8 轮
    .venv\\Scripts\\python.exe diag_scene_jump.py 12
"""
import sys
import time

import bounty
import tracker_reader as reader
import tracker_run as tr


def main(rounds: int = 8):
    device = tr.BountyDevice(4)
    memory, streak = {}, {}
    leave_since = None
    travel_at = 0.0
    for i in range(rounds):
        frame = device.screen()
        if tr.in_battle(frame):
            print(f"[{i:02d}] 战斗中 → 不判断")
            time.sleep(tr.POLL_SECONDS)
            continue
        rows = reader.scan(frame)
        if not rows:
            print(f"[{i:02d}] 追踪栏读空 → 不判断")
            time.sleep(tr.POLL_SECONDS)
            continue
        stub = tr.TrackerRun.__new__(tr.TrackerRun)
        stub.progress_memory, stub.unknown_streak = memory, streak
        stub.observe(rows)
        current = device.read_scene(frame)
        candidates = tr.scene_candidates(rows, memory, streak)
        print(f"[{i:02d}] 当前={current} 候选={candidates}")
        for row in rows:
            objs = ",".join(f"{o.get('monster')}@{o.get('scene')}:{o.get('status')}"
                            f"{'' if not o.get('progress') else '%s/%s' % (o['progress'].get('current'), o['progress'].get('total'))}"
                            for o in row.get("objectives") or [])
            print(f"      {row.get('name')} [{objs or '无目标'}]")
        decision, scene = None, None
        if current is None:
            if candidates: decision, scene = "出发", candidates[0]
        elif current in candidates:
            decision = "留"
            leave_since = None
        elif not candidates:
            decision = "空转（无有活目标）"
            leave_since = None
        elif tr.scene_confirmed_done(rows, current):
            decision, scene = "立即跳", candidates[0]
        else:
            now = time.monotonic()
            leave_since = leave_since or now
            waited = now - leave_since
            if waited >= tr.SCENE_HOLD_SECONDS and now - travel_at >= tr.TRAVEL_COOLDOWN:
                decision, scene = f"计时跳（已等 {waited:.0f}s）", candidates[0]
            else:
                decision = f"等待确认（{waited:.0f}/{int(tr.SCENE_HOLD_SECONDS)}s）"
        print(f"      → {decision}")
        if scene:
            spot = None
            try:
                spot = bounty.chat_spot(device.screen(), scene)
            except RuntimeError as exc:
                print(f"      链接不可用：{exc}")
            if spot is None:
                print("      聊天里没有这个链接，跳过（不重发）")
            else:
                before = current
                device.travel(scene)
                landed = device.wait_field(scene)
                travel_at = time.monotonic() if landed else 0.0
                print(f"      传送 {before} → {scene}：{device.read_scene(device.screen())}（落地确认={landed}）")
                leave_since = None
        time.sleep(tr.POLL_SECONDS)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
