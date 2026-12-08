"""只测「交付」：找右栏可交付任务 → 打开对应 NPC 面板 → 按图标数连点 → 报告提交数量。

不接单、不传送去打怪。

用法：
    .venv\\Scripts\\python.exe diag_delivery_only.py                  # 自动挑第一个可交付任务
    .venv\\Scripts\\python.exe diag_delivery_only.py npc_dongxuan      # 指定 NPC
"""
import sys

import bounty
import tracker_reader as reader
import tracker_run as tr


def main(npc: str | None = None) -> int:
    dev = tr.BountyDevice(4)
    frame = dev.device.screen()
    if tr.in_battle(frame):
        print("当前在战斗中，等这一场打完")
        dev.device.wait(lambda f: not tr.in_battle(f), 20)
        frame = dev.device.screen()
    rows = reader.scan(frame)
    ready = [r for r in rows if r.get("ready") and r.get("npc")]
    print("右栏可交付：", [(r.get("name"), r.get("npc")) for r in ready] or "无")
    if not ready:
        print("没有可交付任务 → 交付流程无法单独验证，先去接单打怪")
        return 1
    if npc:
        ready = [r for r in ready if r.get("npc") == npc]
        if not ready:
            print(f"{npc} 名下没有待交付任务")
            return 1
    item = ready[0]
    print(f"\n目标：{item['name']} → {item['npc']}")
    before = len(bounty.deliver_pills(dev.device.screen()))
    print("交付前面板图标数：", before)
    receipt = dev.prepare_delivery(item)
    print("面板 baseline:", receipt.get("baseline"), " 按钮:", receipt.get("button"))
    submitted = dev.submit_delivery(item, receipt)
    print("本次提交数量：", submitted)
    after = len(bounty.deliver_pills(dev.device.screen()))
    print("交付后面板图标数：", after)
    if isinstance(submitted, int) and submitted > 0:
        print("交付流程可用")
        return 0
    print("交付没有提交任何一项，检查面板形态")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
