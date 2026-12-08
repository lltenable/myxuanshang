"""运行期日志：每步界面操作带时间戳、耗时和失败原因，方便在 PyCharm 控制台盯进度。

用法：
    import runlog
    runlog.install()                # 给 bounty / tracker_* 的界面函数挂日志
    runlog.step('接单', '开始')      # 自己写一行
    runlog.report_state(frame)      # 打一行当前画面判定

控制台格式：
    22:04:41.614 >  开榜:open_board 开始
    22:04:42.577 +  Device.screen 0.96s
    22:04:43.902 !  open_board 失败 2.67s RuntimeError: 等待 board_open 超时 @ bounty.py:349
"""
from __future__ import annotations

import functools
import inspect
import time
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "runs" / "logs"
_FILE = None

MARK = {"info": "·", "op": ">", "ok": "+", "fail": "!", "wait": "~", "state": "=", "tap": "»"}


def _file():
    global _FILE
    if _FILE is None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("%Y%m%d-%H%M%S") + "-run.log"
        _FILE = (LOG_DIR / name).open("a", encoding="utf-8", buffering=1)
        _FILE.write(f"# 本次运行日志 {LOG_DIR / name}\n")
    return _FILE


_LAST = {"t": time.monotonic(), "msg": "（尚无动作）"}


def log(msg: str, kind: str = "info") -> None:
    global _LAST
    _LAST = {"t": time.monotonic(), "msg": msg[:120]}
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = f"{stamp} | {MARK.get(kind, '·')} {msg}"
    print(line, flush=True)
    try:
        _file().write(line + "\n")
    except Exception:
        pass


def _brief(value, limit: int = 48) -> str:
    name = type(value).__name__
    if name in ("Device", "Frame", "TrackerRun", "BountyDevice", "Metered", "ScanGate"):
        return name
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _args(args, kwargs) -> str:
    parts = [_brief(a) for a in args if not callable(a)]
    parts += [f"{k}={_brief(v)}" for k, v in kwargs.items() if not callable(v)]
    return ", ".join(parts)


def _where(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [f for f in frames if f.filename and Path(f.filename).resolve().parent == ROOT]
    if not ours:
        return ""
    f = ours[-1]
    return f" @ {Path(f.filename).name}:{f.lineno} {(f.line or '').strip()}"


def wrap(module, name: str, label: str | None = None, *, quiet: bool = False, floor: float = 0.0):
    """给 module.name 挂日志：非 quiet 的打印开始/完成，失败一律打印原因。"""
    fn = getattr(module, name, None)
    if fn is None or not callable(fn) or getattr(fn, "_logged", False):
        return fn
    label = label or name

    @functools.wraps(fn)
    def inner(*a, **k):
        what = _args(a, k)
        started = time.monotonic()
        if not quiet:
            log(f"{label}({what}) 开始", "op")
        try:
            result = fn(*a, **k)
        except Exception as exc:
            log(f"{label}({what}) 失败 {time.monotonic() - started:.2f}s "
                f"{type(exc).__name__}: {exc}{_where(exc)}", "fail")
            raise
        spent = time.monotonic() - started
        if not quiet or spent >= floor > 0:
            log(f"{label}({what}) 完成 {spent:.2f}s", "ok")
        return result

    inner._logged = True
    setattr(module, name, inner)
    return inner


def wait_pred(module, name: str, label: str):
    """wait 类函数：打出「在等什么」，超时时直接说明卡在这个条件上。"""
    fn = getattr(module, name, None)
    if fn is None or not callable(fn) or getattr(fn, "_waitlog", False):
        return fn

    @functools.wraps(fn)
    def inner(device, predicate, seconds=12, *a, **k):
        target = getattr(predicate, "__name__", "") or "条件"
        if target.startswith("<"):
            target = _source_of(predicate) or "条件"
        log(f"等待 {target}（最多 {seconds}s）", "wait")
        started = time.monotonic()
        try:
            result = fn(device, predicate, seconds, *a, **k)
        except Exception as exc:
            log(f"等不到 {target}，已等 {time.monotonic() - started:.2f}s "
                f"{type(exc).__name__}: {exc}{_where(exc)}", "fail")
            raise
        log(f"等到 {target}（{time.monotonic() - started:.2f}s）", "ok")
        return result

    inner._waitlog = True
    setattr(module, name, inner)
    return inner


def _source_of(predicate) -> str:
    try:
        line = inspect.getsource(predicate).strip().splitlines()[0]
        return line[:100]
    except Exception:
        return ""


def _method(klass, name: str, label: str, *, quiet: bool = False, floor: float = 0.5):
    raw = klass.__dict__.get(name)
    if raw is None or getattr(raw, "_logged", False):
        return getattr(klass, name)
    if isinstance(raw, (classmethod, staticmethod)):
        return raw

    @functools.wraps(raw)
    def inner(self, *a, **k):
        started = time.monotonic()
        try:
            result = raw(self, *a, **k)
        except Exception as exc:
            log(f"{label}({_args(a, k)}) 失败 {time.monotonic() - started:.2f}s "
                f"{type(exc).__name__}: {exc}{_where(exc)}", "fail")
            raise
        spent = time.monotonic() - started
        if not quiet or spent >= floor:
            log(f"{label}({_args(a, k)}) {spent:.2f}s", "tap")
        return result

    inner._logged = True
    return inner


# 这些函数只做画面判定，静默记录，失败时才出声
PREDICATES = (
    "in_battle", "board_open", "chat_visible", "chat_open", "dialog_detail_open",
    "map_open", "world_map_open", "tracker_rows", "tracker_free_rows", "board_rows",
    "row_kills", "detail_kills", "monsters_in", "scene_of", "current_scene",
    "card_open", "auto_panel", "chat_tall", "chat_expand_hit", "chat_link_hit",
)

# 这些是真正的界面动作，开始和结束都记
ACTIONS = (
    "chat_ready", "chat_send", "chat_focus", "chat_teleport", "chat_ensure_tall",
    "chat_clear", "set_chat_channels", "open_board", "close_board", "select_row",
    "accept", "refresh_board", "leave_battle", "travel_to_city", "open_board_by_map",
    "open_board_by_scene", "deliver", "goto_npc", "finish_objectives", "go_to_target",
    "quest_rows", "wait_battle", "fight", "close_panels", "close_detail",
)


def install() -> None:
    import bounty
    import tracker_board
    import tracker_delivery
    import tracker_reader

    if getattr(install, "_done", False):
        return
    install._done = True

    for name in ("cmd", "back"):
        setattr(bounty.Device, name, _method(bounty.Device, name, f"Device.{name}", quiet=True, floor=3.0))
    for name in ("tap", "screen"):
        setattr(bounty.Device, name, _method(bounty.Device, name, f"Device.{name}"))

    for name in PREDICATES:
        wrap(bounty, name, quiet=True)
    for name in ACTIONS:
        wrap(bounty, name)

    wait_pred(bounty, "wait", "bounty.wait")

    for name in ("fill", "confirmed_exclusions", "_ensure_board", "list_edges", "edge_delta"):
        wrap(tracker_board, name, quiet=name in ("list_edges", "edge_delta"))
    for name in ("scan", "read_rows", "scan_rows", "row_scene"):
        if hasattr(tracker_reader, name):
            wrap(tracker_reader, name, quiet=True)
    for name in ("prepare_delivery", "submit_delivery", "confirm_delivery",
                 "current_delivery_entries", "leave_if_no_submit", "reconcile_delivery",
                 "delivery_ready"):
        if hasattr(tracker_delivery, name):
            wrap(tracker_delivery, name, quiet=name in ("delivery_ready", "current_delivery_entries"))

    log("日志已挂载：bounty / tracker_board / tracker_reader / tracker_delivery", "state")


def heartbeat(seconds: float = 8.0) -> None:
    """后台心跳：长时间没有新日志时说明卡在最近那一步，直接打出来。"""
    import threading

    if getattr(heartbeat, "_on", False):
        return
    heartbeat._on = True

    def loop():
        while True:
            time.sleep(seconds)
            idle = time.monotonic() - _LAST["t"]
            if idle >= seconds:
                log(f"…仍在运行，最近一条已是 {idle:.1f}s 前：{_LAST['msg']}", "info")

    threading.Thread(target=loop, daemon=True, name="runlog-heartbeat").start()


def step(tag: str, msg: str, kind: str = "info") -> None:
    log(f"[{tag}] {msg}", kind)


def report_state(frame) -> None:
    """每轮循环打一行画面判定，卡住时一眼看出停在哪一步。"""
    import bounty as b
    flags = (("战斗", b.in_battle), ("赏金榜", b.board_open), ("聊天", b.chat_visible),
             ("地图", b.map_open), ("NPC详情", b.dialog_detail_open))
    on = [k for k, fn in flags if fn(frame)]
    try:
        rows = b.tracker_rows(frame)
        free = b.tracker_free_rows(frame)
    except Exception as exc:
        rows, free = [], f"识别失败({type(exc).__name__}: {exc})"
    log(f"画面 scene={b.current_scene(frame)} 已打开={on or '无'} 追踪栏={len(rows)}行 空余={free}", "state")
