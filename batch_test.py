"""批量调度：接单 → 打怪 → 交付，直到交付满 count 单。

识别全部走 bounty / vision（找图、找色、固定坐标），不使用任何 OCR。

任务身份用图像指纹持久化在 runs/ld-N/quests/ 下：
  {key}-list_title.png    榜单列表里的任务名掩码（18px）——在追踪栏里定位本任务
  {key}-detail_title.png  榜单详情标题的任务名掩码（21.7px）——在 NPC 对话详情里核对
这样进程在任意一步被杀，重启后都能靠指纹核对回执继续跑，不会重复接单或漏交付。

同时持有多少单受追踪栏可见行数限制：追踪栏最多露出 14 行（首行 y=236、行距 34.5px、
底边 y=716），一单最多占 4 行（任务名 + 3 个目标），所以同时持有 3 单是安全上限。
"""
import argparse
import json
import msvcrt
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path

from bounty import (Device, NoCandidate, accept, chat_ready, deliver, finish_objectives,
                    leave_battle, load_quest, open_board, quest_rows, refresh_board, save_quest,
                    tracker_free_rows)
from vision import ROOT

MAX_ACTIVE = 5        # 同时最多持有几单（追踪栏 14 行可见上限的实际约束在接单前逐单检查）
DRAIN_AT = 4          # 攒够几单可交付就一次性排空
COMBAT_SECONDS = 900  # 单单打怪限时


class Batch:
    def __init__(self, folder, index, count, drain_at=DRAIN_AT, require_scene=False):
        self.folder = folder
        self.quests = folder / 'quests'
        self.quests.mkdir(parents=True, exist_ok=True)
        self.index = index
        self.count = count
        self.drain_at = max(1, min(MAX_ACTIVE, int(drain_at)))
        self.require_scene = require_scene
        self.path = folder / 'state.json'
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding='utf-8'))
            if self.data['index'] != index:
                raise RuntimeError('存档实例编号不匹配')
            self._migrate()
        else:
            self.data = dict(index=index, delivered=[], active=[], pending_accept=None, draining=False)

    # ------------------------------------------------------------ 落盘
    def _migrate(self):
        """把 OCR 时代的旧存档迁到图像指纹格式。

        旧存档的 active 记的是任务名和怪物名（OCR 读出来的），没有图像指纹；
        新代码定位任务完全靠接单那一刻裁下来的掩码，旧任务无法接管。
        所以：已交付计数保留，active 和 pending_accept 清空，旧文件另存一份留证。
        """
        if all('key' in item for item in self.data.get('active', [])) \
                and 'key' in (self.data.get('pending_accept') or {'key': None}):
            return
        backup = self.folder / 'backup-ocr'
        backup.mkdir(exist_ok=True)
        if not (backup / 'state.json').exists():
            self.path.replace(backup / 'state.json')
        dropped = [item.get('name') or item.get('key') for item in self.data.get('active', [])]
        pending = self.data.get('pending_accept')
        if pending:
            dropped.append(pending.get('name') or pending.get('key'))
        self.data['active'] = []
        self.data['pending_accept'] = None
        self.data['draining'] = False
        self.save()
        self.record('state_migrated', dropped=dropped,
                    delivered=len(self.data.get('delivered', [])))

    def save(self):
        temp = self.path.with_suffix('.tmp')
        with temp.open('w', encoding='utf-8') as output:
            json.dump(self.data, output, ensure_ascii=False, indent=2)
            output.flush()
            os.fsync(output.fileno())
        temp.replace(self.path)

    def record(self, stage, **details):
        line = json.dumps(dict(time=datetime.now().astimezone().isoformat(), index=self.index,
                               stage=stage, **details), ensure_ascii=False)
        with (self.folder / 'events.jsonl').open('a', encoding='utf-8') as output:
            output.write(line + '\n')
        print(line, flush=True)

    def quest_of(self, item):
        quest = load_quest(self.quests, item['key'])
        if quest is None:
            raise RuntimeError(f'任务指纹缺失：{item["key"]}')
        # 指纹只是两张掩码图；怪物名顺序和场景要靠接单时落盘的记录带回来，
        # go_to_target 靠怪物名顺序决定这一行该传送到哪张野外地图
        quest['key'] = item['key']
        quest['monsters'] = item.get('monsters', [])
        quest['scenes'] = item.get('scenes', [])
        # 任务名文本：交付时对话框里字号不同、图像指纹对不上，只能用文字核对行
        quest['name'] = item.get('name') or ''
        return quest

    # ------------------------------------------------------------ 接单回执
    def before_accept(self, quest):
        """在真正点「接取任务」之前把指纹和待核对记录落盘。"""
        key = time.strftime('%H%M%S')
        save_quest(self.quests, quest, key)
        self.data['pending_accept'] = dict(key=key, kills=quest['kills'], phase='accepted',
                                           monsters=quest.get('monsters', []),
                                           scenes=quest.get('scenes', []),
                                           name=quest.get('name') or '')
        self.save()
        self.record('accept_requested', quest=key, targets=quest['kills'],
                    monsters=quest.get('monsters', []), scenes=quest.get('scenes', []),
                    name=quest.get('name') or '')

    def confirm_accept(self):
        pending = self.data['pending_accept']
        self.data['active'].append(pending)
        self.data['pending_accept'] = None
        self.save()
        self.record('accepted', quest=pending['key'], targets=pending['kills'])

    # ------------------------------------------------------------ 重启恢复
    def recover(self, device):
        pending = self.data['pending_accept']
        if pending:
            quest = self.quest_of(pending)
            frame = leave_battle(device)
            if quest_rows(frame, quest) is None:
                raise RuntimeError(f'待核对接取回执：{pending["key"]}')
            self.confirm_accept()
        for item in list(self.data['active']):
            if item['phase'] != 'delivering':
                continue
            quest = self.quest_of(item)
            frame = leave_battle(device)
            found = quest_rows(frame, quest)
            if found is None:
                # 追踪栏里已经没有这个任务：交付已经生效
                self.data['active'].remove(item)
                self.data['delivered'].append(dict(key=item['key'], kills=item['kills']))
                self.save()
                self.record('delivered', quest=item['key'], total=len(self.data['delivered']),
                            recovered=True)
            elif found[1] is not None:
                item['phase'] = 'ready'
                self.save()
            else:
                raise RuntimeError(f'待核对交付回执：{item["key"]}')

    # ------------------------------------------------------------ 主循环
    def try_accept(self, device, allow_refresh):
        """接一单。

        返回 'accepted'（接到了）/ 'empty'（榜单没有可接的击杀悬赏）/
        'full'（追踪栏剩余行数放不下任何一单）。
        """
        active = self.data['active']
        excluded = [self.quest_of(item)['list_title'] for item in active]
        frame = open_board(device)
        free = tracker_free_rows(frame)
        if free < 2:                    # 至少要放得下「任务名 + 1 个目标」
            return 'full'
        try:
            accept(device, frame, excluded=excluded, before_accept=self.before_accept,
                   max_rows=free, require_scene=self.require_scene)
        except NoCandidate:
            if not allow_refresh:
                raise
            refresh_board(device)
            self.record('board_refreshed')
            return 'empty'
        self.confirm_accept()
        return 'accepted'

    def drain(self, device, ready):
        self.data['draining'] = True
        self.save()
        for item in ready:
            quest = self.quest_of(item)
            item['phase'] = 'delivering'
            self.save()
            self.record('delivery_requested', quest=item['key'])
            deliver(device, quest)
            self.data['active'].remove(item)
            self.data['delivered'].append(dict(key=item['key'], kills=item['kills']))
            self.save()
            self.record('delivered', quest=item['key'], total=len(self.data['delivered']),
                        target=self.count)
        self.data['draining'] = False
        self.save()

    def run(self, device, allow_refresh):
        # 开跑前把队伍频道准备好：锁显示/发送频道到队伍、切长模式，
        # 并确认 12 个传送链接都在聊天记录里。之后所有传送都点链接。
        chat_ready(device)
        self.record('chat_ready')
        self.recover(device)
        idle = 0                       # 连续多少轮既没接单也没推进
        while len(self.data['delivered']) < self.count:
            active = self.data['active']
            capacity = min(MAX_ACTIVE, self.count - len(self.data['delivered']))
            threshold = min(self.drain_at, capacity)
            ready = [item for item in active if item['phase'] == 'ready']
            unfinished = [item for item in active if item['phase'] == 'accepted']

            # 1) 攒够就排空：完成数到阈值，或者手上已经没有未完成的单
            if ready and (self.data.get('draining') or len(ready) >= threshold or not unfinished):
                self.drain(device, ready)
                idle = 0
                continue

            # 2) 打一单
            if unfinished:
                item = unfinished[0]
                quest = self.quest_of(item)
                quest['key'] = item['key']
                finish_objectives(device, quest, COMBAT_SECONDS,
                                  report=lambda info: self.record('target_progress', **info))
                item['phase'] = 'ready'
                self.save()
                self.record('objectives_complete', quest=item['key'])
                idle = 0
                continue

            # 3) 接单：持有数没到上限就继续接
            if len(active) < capacity:
                outcome = self.try_accept(device, allow_refresh)
                if outcome == 'accepted':
                    idle = 0
                elif outcome == 'full':
                    # 追踪栏放不下新单了，手上又全是可交付的：直接排空
                    if ready:
                        self.drain(device, ready)
                        idle = 0
                        continue
                    raise RuntimeError('追踪栏已满且没有可交付的悬赏')
                else:
                    # 榜单上没有可接的击杀悬赏就刷新，**不限刷新次数**（用户要求）
                    idle += 1
                    continue

            raise RuntimeError('当前没有可推进的悬赏')


def main():
    parser = argparse.ArgumentParser(description='赏金任务批量调度（无 OCR）')
    parser.add_argument('--index', type=int, default=4)
    parser.add_argument('--count', type=int, default=50)
    parser.add_argument('--state-root', type=Path, default=ROOT / 'runs')
    parser.add_argument('--refresh', action='store_true', help='榜单无可接任务时用蓝色令旗刷新')
    parser.add_argument('--drain-at', type=int, default=DRAIN_AT,
                        help=f'攒够几单可交付就一次性排空（1~{MAX_ACTIVE}，默认 {DRAIN_AT}）')
    parser.add_argument('--require-scene', action='store_true',
                        help='只接怪物名全部认得出、且都落在已知场景里的悬赏')
    parser.add_argument('--reset', action='store_true', help='清空存档重新开始')
    args = parser.parse_args()
    if args.index < 0 or not 1 <= args.count <= 50:
        parser.error('实例编号需非负，目标交付数需在 1 至 50 之间')
    if not 1 <= args.drain_at <= MAX_ACTIVE:
        parser.error(f'--drain-at 需在 1 至 {MAX_ACTIVE} 之间')

    folder = args.state_root / f'ld-{args.index}'
    folder.mkdir(parents=True, exist_ok=True)
    if args.reset:
        for name in ('state.json', 'events.jsonl'):
            (folder / name).unlink(missing_ok=True)
        if (folder / 'quests').is_dir():
            for path in (folder / 'quests').glob('*.png'):
                path.unlink()

    with (folder / 'worker.lock').open('a+b') as lock, tempfile.TemporaryDirectory() as work:
        lock.seek(0, os.SEEK_END)
        if not lock.tell():
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            parser.exit(1, '这个实例已在运行\n')
        batch = Batch(folder, args.index, args.count, drain_at=args.drain_at,
                      require_scene=args.require_scene)
        device = Device(args.index)
        try:
            batch.run(device, args.refresh)
        except Exception as exc:
            device.evidence(folder / 'last-screen.png')
            batch.record('stopped', reason=str(exc), total=len(batch.data['delivered']))
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
