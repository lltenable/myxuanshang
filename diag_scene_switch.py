"""单独验证「场景跳转」判据：不接单、不交付，只读追踪栏并输出每帧的转场决策。

用法：
    .venv\\Scripts\\python.exe diag_scene_switch.py            # 真机连续采样 20 帧（约 60 秒）
    .venv\\Scripts\\python.exe diag_scene_switch.py 30         # 采样 30 帧

每帧打印：当前场景、各目标状态、候选场景、以及判定结果：
    出发   —— 读不到场景名（在城里），直接去候选场景
    留     —— 当前场景仍有未完成目标（x/y 未满或 pending）
    立即跳 —— 当前场景每个目标都明确完成（行内显示「完成」）
    计时跳 —— 读不出完成状态，累计到 SCENE_HOLD_SECONDS（30 秒）后强制跳
    空转   —— 没有任何有活的目标（该回城交付）
"""
import sys
import time
from pathlib import Path

import bounty
import tracker_reader as reader
import tracker_run as tr


def describe(row):
    parts = []
    for obj in row.get("objectives") or []:
        parts.append(f"{obj.get('monster')}@{obj.get('scene')}:{obj.get('status')}"
                     f"{'' if not obj.get('progress') else '%s/%s' % (obj['progress'].get('current'), obj['progress'].get('total'))}")
    return f"{row.get('name')} [{', '.join(parts) or '无目标'}]"


def main(frames: int = 20):
    device = tr.BountyDevice(4)
    memory, streak = {}, {}
    leave_since = None
    travel_at = 0.0
    log = []
    for i in range(frames):
        frame = device.screen()
        if tr.in_battle(frame):
            log.append((i, "战斗帧", "-", "不判断"))
            print(f"[{i:02d}] 战斗帧 → 不判断（战斗中不判完成）")
            time.sleep(tr.POLL_SECONDS)
            continue
        rows = reader.scan(frame)
        if not rows:
            print(f"[{i:02d}] 追踪栏读空 → 不算没活")
            time.sleep(tr.POLL_SECONDS)
            continue
        stub = tr.TrackerRun.__new__(tr.TrackerRun)
        stub.progress_memory, stub.unknown_streak = memory, streak
        stub.observe(rows)
        current = device.read_scene(frame)
        candidates = tr.scene_candidates(rows, memory, streak)
        print(f"[{i:02d}] 当前场景={current} 候选={candidates}")
        for row in rows:
            print(f"      {describe(row)}")
        if current is None:
            decision = f"出发 → {candidates[0]}" if candidates else "空转"
            leave_since = None
        elif current in candidates:
            decision = "留（本图还有活）"
            leave_since = None
        elif not candidates:
            decision = "空转（没有有活的目标，该回城）"
            leave_since = None
        elif tr.scene_confirmed_done(rows, current):
            decision = f"立即跳 → {candidates[0]}（本图目标明确完成）"
            leave_since = None
        else:
            now = time.monotonic()
            if leave_since is None:
                leave_since = now
            waited = now - leave_since
            if waited >= tr.SCENE_HOLD_SECONDS:
                decision = f"计时跳 → {candidates[0]}（读不出完成状态，已等 {waited:.0f}s）"
                leave_since = None
                travel_at = now
            else:
                decision = f"等待确认（{waited:.0f}/{int(tr.SCENE_HOLD_SECONDS)}s）"
        print(f"      → {decision}")
        log.append((i, current, str(candidates), decision))
        time.sleep(tr.POLL_SECONDS)
    print("--- 决策汇总 ---")
    for i, cur, cand, decision in log:
        print(f"  [{i:02d}] 当前={cur} 候选={cand} → {decision}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
