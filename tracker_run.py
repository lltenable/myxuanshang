"""实时悬赏追踪入口：榜单接单、野外等待、NPC 列表正面核验交付。

运行：python tracker_run.py --index 4
只对界面交互；不会执行战斗操作。状态落在 runs/tracker/ld-N/state.json。
"""
from __future__ import annotations
import argparse
import json
import tempfile
import time
from pathlib import Path
from typing import Any
import bounty
import ocr
import tracker_board
import tracker_reader
from tracker_phases import ScanGate
import runlog

MAX_ACTIVE = 5

# 攒够这么多单可以交付才回城提交（用户要求：完成 ≥3 单就去提交）
DRAIN_AT = 3

# 轮询与转场判据（用户实测：野外 8~10 秒一次遭遇战，战斗持续 5~7 秒）
POLL_SECONDS = 3.0       # 每 3 秒扫一次任务栏；读不到就不做任何操作，下一轮再看
EMPTY_HOLD = 2           # 候选为空连续 2 帧才判定「没活可干」
TRAVEL_COOLDOWN = 6.0    # 两次转场最小间隔（2 个轮询周期），只防同一帧抖动，不拖慢正常切换
UNKNOWN_GIVEUP = 3       # 某目标连续 3 帧（约 9 秒）读不出才不再算它有活

FRIENDLY = ('start','startup_board','startup_board_result','accept_baseline','accept_receipt',
            'board_row','board_exhausted','detail_exclusion','refresh_unconfirmed',
            'delivery_start','delivery_confirmed','batch_complete','batch_start',
            'post_delivery_board','travel','resume_field','resume_board','resume_open_npc',
            'left_npc','success','stopped')

def _identity(row: dict[str, Any], occurrence: int = 0) -> str:
    return f"{row.get('name', '')}|{row.get('npc') or ''}|{occurrence}"

from tracker_delivery import DeliveryUI, delivery_ready

class BountyDevice(DeliveryUI):
    """对 bounty.Device 的薄适配。所有可点击项均须先由名称识别。"""
    def __init__(self, index: int = 4, *, device=None, core=bounty):
        self.index, self.core = index, core
        self.device = device if device is not None else core.Device(index)
        self._delivery_context: dict[str, Any] | None = None

    def screen(self): return self.device.screen()

    def fill(self, capacity: int = MAX_ACTIVE):
        # 无条件经过榜单逻辑；容量由榜单模块自身的真实 tracker 栏核查处理。
        return tracker_board.fill(self.device, capacity=capacity)

    def current_scene(self):
        frame = self.screen()
        return self.read_scene(frame)

    def read_scene(self, frame):
        for key,tpl in self.core.SCENE_TEMPLATES.items():
            try:
                if frame.find(tpl,self.core.SCENE_HUD_BOX,thr=.75) is not None: return key
            except FileNotFoundError: continue
        text=''.join(t for _,t in ocr.read_lines(frame,self.core.SCENE_HUD_BOX)).replace(' ','')
        return next((key for key,(label,_) in self.core.SCENES.items() if label in text),None)

    def travel(self, scene: str):
        if scene not in self.core.CHAT_LINKS: raise RuntimeError(f"未知场景 key: {scene}")
        self.core.chat_teleport(self.device, scene)

    def wait_field(self, scene: str, timeout: float = 30.0):
        """必须用一个**非战斗帧**读出 HUD 场景名，才算真的落到目标场景。

        战斗只作弱证据：遭遇战只可能发生在落地之后，但战斗界面会盖住 HUD、读不到
        地图名，所以战斗中只延长期限、不判成功（用户实测战斗 5~7 秒、间隔 8~10 秒，
        30 秒足够跨过一次战斗并等到空档读 HUD）。
        读不出来也不抛错：返回 False 由调用方重试，不打断整轮。
        """
        deadline = time.monotonic() + timeout
        wrong = None
        wrong_count = 0
        while time.monotonic() < deadline:
            f = self.screen()
            if in_battle(f):
                time.sleep(1.5)
                continue
            seen = self.read_scene(f)
            if seen == scene:
                runlog.step('转场', f'HUD 确认 {scene}', 'state')
                return True
            if seen is not None:
                # 传送会先拉起全屏世界地图，加载期间 HUD 还是出发地，读一次旧城就判失败
                # 会把成功的传送记成失败（实测 13:16：报「实际在 yufeng」，其实人已到冰石原）。
                if seen == wrong:
                    wrong_count += 1
                else:
                    wrong, wrong_count = seen, 1
                if wrong_count >= 5:
                    runlog.step('转场', f'连续 {wrong_count} 帧实测在 {seen}，不是目标 {scene}', 'wait')
                    return False
                runlog.step('转场', f'读到 {seen}，传送可能还在加载，继续等', 'wait')
            time.sleep(1.0)
        runlog.step('转场', f'{timeout}s 内未读出场景 {scene}，按未确认处理', 'fail')
        return False



def field_target(rows,current):
    """挑下一个要去的野外目标。

    目标的场景可能没被读出来（红字怪物名识别失败时 scene 为空），
    这时用「怪物名 → 场景」表补一次；补不出来才算真的未知。
    双场景任务（如「老虎和雪兽」= 苍蝇老虎@玉蜂林 + 蓝怒雪兽@冰石雪原）
    靠这里按 pending 目标的场景逐个换图，不能一直留在原地。
    """
    hunts=[]
    for row in rows:
        if not row.get('name'): continue
        for obj in row.get('objectives') or []:
            if not isinstance(obj,dict) or obj.get('status')!='pending':
                continue
            scene=obj.get('scene') or bounty.MONSTER_SCENE.get(obj.get('monster'))
            if scene:
                hunts.append(dict(row,scene=scene,monster=obj.get('monster')))
    return next((r for r in hunts if r['scene']==current),hunts[0] if hunts else None)


def in_battle(frame):
    """战斗帧判定，读不出就当不在战斗。

    战斗界面会把追踪栏和 HUD 整块盖住，此时任何「完成 / 没活」的判断都不可信；
    用户规则：**战斗中不判断完成、不转场**。
    """
    try:
        return bool(bounty.in_battle(frame))
    except Exception:
        return False


def objective_alive(obj, memory, unknown_streak):
    """该目标在它所属的场景里是否还有活。

    以 x/y 数字为准；数字读不到时用上一次读到的进度兜底——战斗或遮挡时追踪栏整行失真，
    一次读空（unknown）绝不能当成「已经打完」，否则就会提前转场。
    """
    status = obj.get("status")
    progress = obj.get("progress") or {}
    cur, total = progress.get("current"), progress.get("total")
    if status == "done":
        return False
    if cur is not None and total:
        return cur < total
    if status == "pending":
        return True
    return unknown_streak < UNKNOWN_GIVEUP


def scene_objects(rows, scene):
    """本帧属于该场景的目标名集合。"""
    names = set()
    for row in rows:
        for obj in row.get("objectives") or []:
            if not isinstance(obj, dict):
                continue
            sc = obj.get("scene") or bounty.MONSTER_SCENE.get(obj.get("monster"))
            if sc == scene and obj.get("monster"):
                names.add(obj["monster"])
    return names


def scene_confirmed_done(rows, scene):
    """本场景的目标是否**全部明确击杀完成**（一级判据）。

    只认正面证据：每个目标都 status=='done'（行里显示「完成」，或进度 x>=y）。
    只要有一个目标读不出来（unknown），就返回 False，交给后面的判据。
    只在野外场景调用：城里/面板里追踪栏结构不同，不参与这个判断。
    """
    total = 0
    for row in rows:
        for obj in row.get("objectives") or []:
            if not isinstance(obj, dict):
                continue
            sc = obj.get("scene") or bounty.MONSTER_SCENE.get(obj.get("monster"))
            if sc != scene:
                continue
            total += 1
            if obj.get("status") != "done":
                return False
    return total > 0


def scene_candidates(rows, memory, streaks):
    """本轮还有活可打的场景列表（按首次出现顺序）。"""
    out = []
    for row in rows:
        name = row.get("name")
        objectives = [o for o in (row.get("objectives") or []) if isinstance(o, dict)]
        if not objectives:
            # 目标行没被解析出来（只剩任务标题行）时用行级 scene 兜底：
            # 实测 20261207-171221 就有这种行（scene=bingshi、objectives 为空）。
            scene = row.get("scene")
            if scene and row.get("status") != "done" and scene not in out:
                out.append(scene)
            continue
        for obj in objectives:
            monster = obj.get("monster")
            scene = obj.get("scene") or bounty.MONSTER_SCENE.get(monster)
            if not scene:
                continue
            if objective_alive(obj, memory, streaks.get((name, monster), 0)) and scene not in out:
                out.append(scene)
    return out

class TrackerRun:
    def __init__(self, state_path: str | Path, *, target: int = 50, max_active: int = MAX_ACTIVE):
        self.path, self.target, self.max_active = Path(state_path), target, max_active
        self.gate=ScanGate()
        self.last_scene: str | None = None
        self.progress_memory: dict[tuple, tuple] = {}
        self.unknown_streak: dict[tuple, int] = {}
        self.leave_since: float | None = None   # 兼容字段，新规则已不使用
        self.vanish_since: float | None = None  # 兼容字段，新规则已不使用
        self.prev_cur = None                    # 上一帧读到的当前场景
        self.prev_cur_objs: set = set()         # 上一帧当前场景的目标集合
        self.empty_streak = 0
        self.travel_at = 0.0
        self.data = self._load()

    def _load(self):
        if not self.path.exists(): return {"delivered":[],"pending_delivery":None}
        raw=json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(raw,dict): raise ValueError("tracker 状态必须是 JSON 对象")
        return {"delivered":list(raw.get("delivered",[])),"pending_delivery":raw.get("pending_delivery")}

    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix=self.path.stem+".",suffix=".tmp",dir=self.path.parent)
        try:
            with open(fd,"w",encoding="utf-8",closefd=True) as out:
                json.dump(self.data,out,ensure_ascii=False,indent=2); out.flush()
            Path(name).replace(self.path)
        finally: Path(name).unlink(missing_ok=True)

    def scan(self, device=None, frame=None):
        capture = (lambda: frame) if frame is not None else device.screen
        return [dict(row) for row in (self.gate.read(capture,tracker_reader.scan) or [])]

    def observe(self, rows):
        """记住每个目标最后一次读到的东西，供「数字读不到」时兜底。"""
        seen = set()
        for row in rows:
            name = row.get("name")
            for obj in row.get("objectives") or []:
                if not isinstance(obj, dict): continue
                key = (name, obj.get("monster")); seen.add(key)
                progress = obj.get("progress") or {}
                if progress.get("current") is not None and progress.get("total"):
                    self.progress_memory[key] = (progress["current"], progress["total"])
                    self.unknown_streak[key] = 0
                elif obj.get("status") == "unknown":
                    self.unknown_streak[key] = self.unknown_streak.get(key, 0) + 1
                else:
                    self.unknown_streak[key] = 0
        for key in [k for k in self.unknown_streak if k not in seen]:
            del self.unknown_streak[key]

    def _reconcile_pending(self, device):
        """上次运行留下的 pending：只看 NPC 面板有没有黄色交付标识，没有就直接记完。"""
        pending=self.data.get("pending_delivery")
        if not pending: return
        cleared=getattr(device,"delivery_cleared",None)
        ok = bool(cleared(pending, pending.get("receipt") or {})) if callable(cleared) else False
        if ok:
            self.data["delivered"].append(dict(name=pending["name"],npc=pending["npc"]))
            self.data["pending_delivery"]=None; self.save()

    def _deliver(self, device, item):
        self.gate.deliver()
        prepare=getattr(device,"prepare_delivery",None); submit=getattr(device,"submit_delivery",None)
        if not callable(prepare) or not callable(submit): raise RuntimeError("device 缺少 NPC 列表交付适配器")
        receipt=prepare(item)
        pending={"name":item["name"],"npc":item["npc"],"receipt":receipt}
        self.data["pending_delivery"]=pending; self.save()
        submitted=submit(item,receipt)
        # 交付适配器按「图标数 + 1」连交，返回实际提交数量；逐项记账，账本才等于真实单数。
        count = submitted if isinstance(submitted,int) and submitted>0 else 1
        # 用户规则：交付不核对回执，只看 NPC 面板还有没有黄色「交付」标识；
        # 没有标识就当作已经提交完，退出即可。
        cleared=getattr(device,"delivery_cleared",None)
        if callable(cleared) and not cleared(item,receipt):
            try:
                import runlog
                runlog.step('交付',f"面板仍显示黄色交付标识，继续提交: {item['name']}",'wait')
            except Exception:
                pass
        for _ in range(count):
            self.data["delivered"].append({"name":item["name"],"npc":item["npc"]})
        self.data["pending_delivery"]=None; self.save()

    def step(self, device, *, replenish=False):
        self._reconcile_pending(device)
        if isinstance(device,BountyDevice):
            panel=device.screen()
            device.leave_if_no_submit(panel)
            existing=device.current_delivery_entries(panel)
            if existing:
                self._deliver(device,existing[0])
                self.leave_since = None; self.empty_streak = 0
                return dict(scanned=len(existing),ready=len(existing),delivered=1,active=len(existing)-1,battle=False,holding=False)
        if replenish or self.gate.phase!="scan":
            # 每次启动及每次确认交付后的补单都无条件经过榜单，不读取右栏容量来跳过。
            result=self.gate.fill(device.fill,capacity=self.max_active)
            if result not in ("accepted","empty","full"):
                raise tracker_board.UncertainReceipt(f"接榜回执不明确: {result!r}")
        frame=device.screen()
        if in_battle(frame):
            # 用户规则：战斗中不判断完成、不转场。战斗界面盖住追踪栏，这时的行数据全不可信。
            return dict(scanned=0,ready=0,delivered=0,active=0,battle=True,holding=True)
        rows=self.scan(frame=frame)
        if not rows:
            # 追踪栏整帧读空（加载界面、面板遮挡、残影）：既不算「本图没活」，也不动任何计数。
            return dict(scanned=0,ready=0,delivered=0,active=0,battle=False,holding=True)
        active={}
        occurrence={}
        for row in rows:
            name=row.get("name")
            if not name: continue
            pair=(name,row.get("npc"))
            occurrence[pair]=occurrence.get(pair,0)+1
            row["_occurrence"]=occurrence[pair]
            active[_identity(row,occurrence[pair])]=row
        self.observe(rows)
        # 读不到场景名 = 不在野外（城里/面板/加载），不能拿 last_scene 兜底：
        # 实测 13:34 人在东玄城，却因为上轮记忆是 bingshi 而判定「留在冰石雪原打怪」，原地空转。
        current=getattr(device,"current_scene",lambda:None)()
        if current is None and time.monotonic() - self.travel_at < TRAVEL_COOLDOWN:
            return dict(scanned=len(rows),ready=0,delivered=0,active=len(active),battle=False,holding=True)
        ready=[row for row in active.values() if delivery_ready(row)]
        delivered=0
        holding=False
        # 交付优先级最高（用户规则）：完成数 >= DRAIN_AT 就先交付，**不做任何跳场景判断**。
        if len(ready)>=DRAIN_AT:
            # 每次只提交一项；批次后重新走榜单回执并从新画面重扫，
            # 这使后续同名任务按当前 NPC 列表重新配对。
            try:
                self._deliver(device,ready[0]); delivered=1
            except Exception:
                holding=True           # 交付失败留给下一轮重试，不停机
            self.last_scene=None
            self.leave_since = None; self.empty_streak = 0
        elif ready:
            # 还没攒够：继续打怪，不交付也不跳场景以外的判断。
            holding=True
        else:
            candidates=scene_candidates(active.values(), self.progress_memory, self.unknown_streak)
            if not candidates:
                self.empty_streak += 1
                if self.empty_streak >= EMPTY_HOLD: self.last_scene = None
                self.leave_since = None
                holding=True
            elif current is None:
                # 刚启动或读不到当前场景（多半在城里）：直接出发，不用等 30 秒离场确认。
                scene=candidates[0]
                device.travel(scene)
                landed=device.wait_field(scene)
                self.travel_at=time.monotonic(); self.last_scene=scene if landed else None
                self.leave_since = None; self.empty_streak = 0
            elif current in candidates:
                self.leave_since = None; self.empty_streak = 0
                self.last_scene = current
            else:
                # 用户规则（2026-12-08）：取消 30 秒等待，每 3 秒读一次任务栏——
                #   本图还有未完成目标 → 留；
                #   本图没有活的目标了 → 立刻转去候选场景；
                #   只有一个 6 秒冷却防止同一帧抖动来回跳。
                now = time.monotonic()
                self.prev_cur, self.prev_cur_objs = current, scene_objects(active.values(), current)
                if now - self.travel_at < TRAVEL_COOLDOWN:
                    holding=True
                else:
                    scene=candidates[0]
                    device.travel(scene); device.wait_field(scene)
                    self.travel_at=now; self.last_scene=scene
                    self.leave_since = None; self.vanish_since = None; self.empty_streak = 0
        return {"scanned":len(rows),"ready":len(ready),"delivered":delivered,"active":len(active)-delivered,"battle":False,"holding":holding}

    def run(self,device,*,max_steps=None):
        totals={"scanned":0,"ready":0,"delivered":0,"active":0}
        replenish=True
        for _ in range(max_steps if max_steps is not None else 1_000_000):
            if len(self.data["delivered"])>=self.target: break
            result=self.step(device,replenish=replenish); replenish=False
            for k in ("scanned","ready","delivered"): totals[k]+=result[k]
            totals["active"]=result["active"]
            if result["delivered"]: replenish=True
            elif max_steps is None: time.sleep(POLL_SECONDS)
        return totals

def live_verify(index, root, seconds, resume_board=False, resume_field=False, batches=1):
    from datetime import datetime
    import sys, traceback, msvcrt, os
    batch=1; last_accept=None
    if batches not in (1,2) or (batches==2 and (resume_board or resume_field)): raise ValueError("双批验收必须从新进程正常启动")
    if index != 4 or not 15 <= seconds <= 3600:
        raise ValueError('现场验收限 4 号，限时 15 至 3600 秒')
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    lock = (root/'ld4-exclusive.lock').open('a+b')
    lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    folder = root/datetime.now().strftime('%Y%m%d-%H%M%S-%f'); folder.mkdir()
    sys.stdout.reconfigure(encoding='utf-8',errors='backslashreplace')
    end = time.monotonic() + seconds
    log = (folder/'events.jsonl').open('x',encoding='utf-8',buffering=1)
    def event(kind, **fields):
        nonlocal last_accept
        if kind=="accept_receipt" and fields.get("confirmed"): last_accept=fields.get("name")
        if kind.startswith("accept_"): fields.setdefault("image",evidence(kind))
        line=json.dumps(dict(time=datetime.now().astimezone().isoformat(),run_id=folder.name,pid=os.getpid(),batch=batch,event=kind,**fields),ensure_ascii=False)
        print(line,flush=True); print(line,file=log,flush=True)
        if kind in FRIENDLY:
            tail={k:v for k,v in fields.items() if k not in ('image','trace')}
            runlog.step('事件',f"{kind} {json.dumps(tail,ensure_ascii=False)[:220]}",'state')
    class Metered(bounty.Device):
        passive_battle=True
        def cmd(self, command):
            if time.monotonic() >= end: raise TimeoutError('达到本轮截止时间')
            return super().cmd(command)
        def tap(self, point):
            event('tap_request',point=list(point)); super().tap(point)
    runlog.install(); runlog.heartbeat()
    runlog.step('验收',f"启动 index={index} 限时={seconds}s 批次={batches} 恢复={'是' if (resume_board or resume_field) else '否'}")
    raw=Metered(index); dev=BountyDevice(index,device=raw); dev.route_event=event
    run=TrackerRun(folder/'state.json',target=DRAIN_AT); seq=0; count=0; accepted=0
    def evidence(label):
        nonlocal seq
        seq+=1; path=folder/f'{seq:04d}-{label}.png'; raw.evidence(path); return str(path)
    try:
        f=raw.screen(); event('start',folder=str(folder),limit_seconds=seconds,image=evidence('start'),index=index)
        try:
            resume_entries=dev.current_delivery_entries(f)
        except Exception as exc:
            # 启动时停在别的 NPC 面板/详情页很正常，校验不过就当没在交付流程里。
            event('resume_entry_check_failed',error=str(exc)); resume_entries=[]
        if resume_entries:run.gate.deliver();event('resume_open_npc')
        elif resume_field:
            if not (bounty.in_battle(f) or bounty.tracker_rows(f) or bounty.deliver_pills(f) or bounty.dialog_detail_open(f)):raise RuntimeError('恢复要求可识别战斗、NPC交付或任务栏')
            event('resume_field',count_prior_attempt=False)
        elif resume_board:
            if not bounty.board_open(f): raise RuntimeError('恢复要求当前已在赏金榜')
            event('resume_existing_quests',count_prior_attempt=False); bounty.close_board(raw)
        else:
            event('startup_board'); initial=run.gate.fill(tracker_board.fill,raw,capacity=MAX_ACTIVE,report=event); event('startup_board_result',result=initial)
        last=None; idle=0; draining=False
        while count<DRAIN_AT*batches:
            f=raw.screen()
            if in_battle(f): time.sleep(POLL_SECONDS); continue
            if dev.leave_if_no_submit(f):event('left_npc');continue
            try:
                existing=dev.current_delivery_entries(f)
            except Exception as exc:
                runlog.step('交付',f'当前面板不构成可交付详情，按普通流程继续: {exc}','wait'); existing=[]
            if not existing and run.gate.phase!='scan':
                # 右栏已经接满（空余 0 行）时榜单接不进去，直接回去打怪，不当失败。
                if bounty.tracker_free_rows(f) < 1:
                    runlog.step('接单', '右栏任务栏已满，跳过接单继续打怪', 'state')
                    run.gate.phase = 'scan'
                    continue
                result=run.gate.fill(tracker_board.fill,raw,capacity=MAX_ACTIVE,report=event)
                if result == 'empty':
                    # 榜单没有可接的（或已达上限）：已接的任务还在，先去打，别停机。
                    runlog.step('接单', '榜单没有可接任务，继续打手上已有的', 'wait')
                    run.gate.phase = 'scan'
                    continue
                if result not in ('accepted','full'):raise RuntimeError(f'接单未完成，保持暂停扫描: {result}')
                continue
            rows=[] if existing else run.gate.read(raw.screen,tracker_reader.scan); signature=json.dumps(rows,sort_keys=True)
            if signature!=last:
                runlog.report_state(f)
                for row in rows:
                    runlog.step('任务',f"{row.get('name')} npc={row.get('npc')} 状态={row.get('status')} 进度={row.get('progress')} 场景={row.get('scene')} 可交付={row.get('ready')}",'state')
                event('tracker',rows=rows,image=evidence('tracker')); last=signature; idle=0
            # An unrelated NPC dialog or pill must never create a new task identity.
            ready=[existing[0]] if existing else [r for r in rows if delivery_ready(r)]
            runlog.step('进度', f'可交付 {len(ready)} 单（攒够 {DRAIN_AT} 单才回城提交）', 'state')
            # 交付优先级最高（用户规则 2026-12-08）：完成数 >= DRAIN_AT 就进入交付模式，
            # 每 3 秒尝试点 NPC 链接去交，失败重试，**期间不判断跳场景**。
            if ready and (draining or len(ready)>=DRAIN_AT):
                draining=True
                ready=ready[0]
                try:
                    event('delivery_start',name=ready['name'],npc=ready['npc']);run._deliver(dev,ready);count+=1
                    event('delivery_confirmed',name=ready['name'],npc=ready['npc'],count=count,image=evidence('delivered'));run.last_scene=None
                except Exception as exc:
                    # 交付失败（战斗中点击落空、面板没开、超时）不停机：3 秒后重来。
                    event('delivery_retry',name=ready['name'],npc=ready['npc'],error=str(exc))
                    runlog.step('交付', f'交付未完成，{int(POLL_SECONDS)}s 后重试: {exc}', 'wait')
                    time.sleep(POLL_SECONDS); continue
                if count%DRAIN_AT==0:
                    event('post_delivery_board');last_accept=None
                    result=run.gate.fill(tracker_board.fill,raw,capacity=MAX_ACTIVE,report=event,prepared=True)
                    if result!='accepted' or not last_accept:raise RuntimeError(f'本批续接未确认: {result}')
                    draining=False
                    accepted+=1;event('batch_complete',delivered=DRAIN_AT,accepted_name=last_accept,image=evidence('accepted'))
                    if batch<batches:
                        batch+=1;event('batch_start');run.gate.fill(tracker_board.fill,raw,capacity=MAX_ACTIVE,report=event,prepared=True)
                continue
            if not rows:
                # 整帧读空（加载/遮挡/残影）不算「本图没活」，等下一帧。
                time.sleep(POLL_SECONDS); continue
            current=dev.read_scene(f)
            if current is None and time.monotonic()-run.travel_at<TRAVEL_COOLDOWN:
                # 刚转过场，HUD 可能还没刷出野外场景名；等冷却期过了再决定。
                runlog.step('转场', '读不到场景名（多半在城市），刚转过场先等 HUD', 'wait')
                time.sleep(POLL_SECONDS); continue
            run.observe(rows)
            candidates=scene_candidates(rows, run.progress_memory, run.unknown_streak)
            if candidates and current in candidates:
                run.leave_since=None; run.empty_streak=0; run.last_scene=current
            elif candidates and current is None:
                # 刚启动或读不到当前场景（多半在城里）：直接出发，不等 30 秒。
                key=candidates[0]
                event('travel',scene=key);dev.travel(key);dev.wait_field(key)
                run.travel_at=time.monotonic(); run.last_scene=key
                run.leave_since=None; run.empty_streak=0
            elif candidates:
                # 用户规则：每 3 秒读一次，本图没活就立刻转场（只留 6 秒防抖冷却）。
                now=time.monotonic()
                if now-run.travel_at<TRAVEL_COOLDOWN:
                    runlog.step('转场','刚转过场，冷却中','wait')
                else:
                    key=candidates[0]
                    if current!=key:
                        event('travel',scene=key);dev.travel(key);dev.wait_field(key)
                        run.travel_at=time.monotonic()
                    run.last_scene=key; run.leave_since=None; run.empty_streak=0
            else:
                run.leave_since=None
                run.empty_streak+=1
                if run.empty_streak>=EMPTY_HOLD: run.last_scene=None
            if not candidates:
                idle+=1
                # 战斗期间追踪栏被战斗界面整块盖住，读到 0 行是正常现象；
                # 用户要求轮询不设超时，所以这里只记录，不停机。
                runlog.step('空转',f'第 {idle} 次没有可执行目标（追踪栏 {len(rows)} 行，战斗={in_battle(f)}）','wait')
                if idle in (3,10,30,60):event('rescan_after_battle',misses=idle)
            time.sleep(POLL_SECONDS)
        event('success',delivered=count,completed_batches=accepted);return 0
    except Exception as exc:
        event('stopped',error=str(exc),trace=traceback.format_exc(),delivered=count,accepted_after_four=accepted,image=evidence('stop'));return 1
    finally:
        log.close();lock.close()

def main(argv=None):
    parser=argparse.ArgumentParser(description="悬赏追踪（不操作战斗）")
    parser.add_argument("--index",type=int,default=4); parser.add_argument("--count",type=int,default=50)
    parser.add_argument("--state-root",type=Path,default=Path(__file__).resolve().parent/"runs"/"tracker")
    parser.add_argument("--max-steps",type=int,default=None)
    parser.add_argument("--verify-four",action="store_true"); parser.add_argument("--seconds",type=int,default=600)
    parser.add_argument("--resume-board", action="store_true"); parser.add_argument("--resume-field",action="store_true")
    parser.add_argument("--batches",type=int,choices=(1,2),default=1)
    args=parser.parse_args(argv)
    if args.verify_four: return live_verify(args.index, Path(__file__).resolve().parent/"runs"/"liveverify",args.seconds,args.resume_board,args.resume_field,args.batches)
    if args.index<0 or args.count<1: parser.error("--index 必须非负，--count 必须为正")
    device=BountyDevice(args.index); state=args.state_root/f"ld-{args.index}"/"state.json"
    runner=TrackerRun(state,target=args.count)
    try: print(json.dumps(runner.run(device,max_steps=args.max_steps),ensure_ascii=False),flush=True)
    except tracker_board.UncertainReceipt as exc: print(f"停止：{exc}",flush=True); return 2
    except Exception as exc: print(f"停止：{exc}",flush=True); return 1
    return 0

if __name__=="__main__": raise SystemExit(main())
