"""NPC 清单识别、交付及回执核对。"""
from __future__ import annotations
import time
from typing import Any
import ocr
import tracker_reader

class DeliveryUI:
    def list_total(self, frame, npc):
        import re
        if not hasattr(frame,'crop'): return None
        label=next((n for n,k in tracker_reader.NPC_BY_NAME.items() if k==npc),None)
        if not label: return None
        header=''.join(t for _,t in ocr.read_lines(frame,(300,525,900,600),scale=2)).replace(' ','')
        m=re.search(re.escape(label)+r'(\d+)个任务',header)
        if not m: return None
        rows=''.join(t for _,t in ocr.read_lines(frame,self.core.DLG_LIST_BOX))
        return int(m[1]) if any(s in rows for s in ('进行中','接受','交付')) else None

    def _open_npc_list(self, npc: str):
        if npc not in self.core.CHAT_LINKS: raise RuntimeError(f"未知交付 NPC key: {npc}")
        self.core.close_board(self.device)
        dialog=lambda f: bool(self.core.deliver_pills(f)) or self.core.dialog_detail_open(f)
        f=self.screen()
        if npc=='npc_zahuo':
            import re
            def shop(x):
                if self.core.dialog_detail_open(x):return '杂货店老板' in ''.join(t for _,t in ocr.read_lines(x,(400,190,1350,375)))
                return bool(self.core.deliver_pills(x)) and any(re.fullmatch(r'杂货店老板(?:\d+)?个任务',s.strip()) for _,s in ocr.read_lines(x,(250,530,750,680)))
            def city(x):return any('仙朵拉城' in s for y,s in ocr.read_lines(x,(1280,0,1598,95)) if y<35)
            if shop(f):return f
            if not city(f):
                self.core.chat_teleport(self.device,npc,clicks=1)
                f=self.device.wait(city,seconds=60)
            if not shop(f):
                self.core.chat_teleport(self.device,npc,clicks=1)
                f=self.device.wait(shop,seconds=60)
            return f
        if not dialog(f) and self.list_total(f,npc) is not None:return f
        if npc=='npc_dongxuan':
            emit=getattr(self,'route_event',lambda *a,**k:None)
            def identity(x):
                if dialog(x):
                    box=(470,190,1130,345) if self.core.dialog_detail_open(x) else (0,530,950,610)
                    return '东玄守卫队长' in ''.join(t for _,t in ocr.read_lines(x,box))
                title=''.join(t for _,t in ocr.read_lines(x,(260,560,700,690)))
                option=''.join(t for _,t in ocr.read_lines(x,(920,625,1240,700)))
                return '东玄守卫队长' in title and '查看任务' in option
            def open_task_list(x):
                title=''.join(t for _,t in ocr.read_lines(x,(260,560,700,690)))
                option=''.join(t for _,t in ocr.read_lines(x,(920,625,1240,700)))
                if '东玄守卫队长' not in title or '查看任务' not in option:
                    raise RuntimeError('队长身份/查看任务入口未双重核实')
                from PIL import Image
                crop=Image.fromarray(x.crop((900,625,1240,700))).resize((2040,450),Image.Resampling.LANCZOS)
                words=ocr.ocr_words(crop)
                selected=[w for w in words if w[0] in ('查看','任务','与','兑换','奖励')]
                if not selected: raise RuntimeError('未定位查看任务词框')
                x0=min(w[1] for w in selected);y0=min(w[2] for w in selected)
                x1=max(w[1]+w[3] for w in selected);y1=max(w[2]+w[4] for w in selected)
                point=(900+(x0+x1)//12,625+(y0+y1)//12)
                emit('npc_view_tasks_tap',point=list(point))
                self.device.tap(point)
                return self.device.wait(lambda z:dialog(z) or self.list_total(z,npc) is not None,seconds=12)
            def city(x):
                # 中文城市名用「包含」而不是精确相等：实机 OCR 会带前缀噪声
                # （实测 (1280,0,1598,95) 读出 '严0．东玄城'），精确匹配永远不成立，
                # 导致人已经在东玄城却等满 60 秒超时。
                return any('东玄城' in t for _,t in ocr.read_lines(x,(1280,0,1598,95)))
            def tap_link(x,stage):
                # 野外战斗中聊天面板被战斗界面盖住，点击会落空（实测 15:41 交付时卡在这里：
                # 人还在冰石雪原打怪，点队长链接无效，city 判据永远不成立，等满 60 秒超时）。
                # 战斗只有 5~7 秒，等这一场打完再点，不碰自动战斗开关。
                try:
                    if self.core.in_battle(self.device.screen()) is True:
                        self.device.wait(lambda z: not self.core.in_battle(z), 20)
                        x = self.screen()
                except Exception:
                    pass
                pt=self.core.chat_spot(x,npc)
                if not pt:raise RuntimeError('当前帧未匹配东玄守卫队长链接: '+stage)
                emit(stage,point=list(pt));self.device.tap(pt)
            if dialog(f):
                if not identity(f):raise RuntimeError('已开面板与东玄守卫队长身份未匹配')
                emit('npc_panel_reused',npc=npc);return f
            if identity(f):
                emit('npc_dialog_reused',npc=npc)
                return open_task_list(f)
            if not city(f):tap_link(f,'npc_city_tap')
            streak=0
            def stable(x):
                nonlocal streak
                streak=streak+1 if city(x) else 0
                return streak>=2
            try:
                if self.core.in_battle(self.device.screen()) is True:
                    self.device.wait(lambda x: not self.core.in_battle(x), 20)
            except Exception: pass
            f=self.device.wait(stable,seconds=60);emit('npc_city_verified',city='东玄城')
            if identity(f):return f if dialog(f) else open_task_list(f)
            tap_link(f,'npc_walk_tap');f=self.device.wait(identity,seconds=60)
            emit('npc_identity_verified',npc=npc)
            if dialog(f): return f
            return open_task_list(f)
        if dialog(f): return f
        if npc=='npc_jingling':
            city=lambda f: '精灵城' in ''.join(t for _,t in ocr.read_lines(f,self.core.SCENE_HUD_BOX))
            if not city(f):
                self.core.chat_teleport(self.device,npc,clicks=1)
                self.device.wait(city,seconds=60)
            self.core.chat_teleport(self.device,npc,clicks=1)
        else: self.core.chat_teleport(self.device,npc)
        return self.device.wait(dialog,seconds=60)

    def leave_if_no_submit(self, frame):
        if self.core.deliver_pills(frame) or self.core.dialog_detail_open(frame): return False
        header=''.join(t for _,t in ocr.read_lines(frame,(0,535,950,610)))
        if not any(n in header for n in tracker_reader.NPC_BY_NAME):return False
        from PIL import Image
        im=Image.fromarray(frame.crop((0,520,1550,890))).resize((4650,1110),Image.Resampling.LANCZOS)
        words=ocr.ocr_words(im)
        for i,(t,x,y,w,h) in enumerate(words):
            if t=='离' and i+1<len(words) and words[i+1][0]=='开':
                _,x2,y2,w2,h2=words[i+1];w=x2+w2-x;t='离开'
            if t=='离开':
                self.device.tap((int((x+w/2)/3),int(520+(y+h/2)/3)))
                self.device.wait(lambda f:not any(n in ''.join(t for _,t in ocr.read_lines(f,(0,535,950,610))) for n in tracker_reader.NPC_BY_NAME) and bool(self.core.tracker_rows(f)),seconds=12)
                return True
        raise RuntimeError('已结束交付，未定位离开按钮')

    def current_delivery_entries(self, frame):
        if not self.core.dialog_detail_open(frame):
            return self.open_entries(frame)
        import re, unicodedata
        title=unicodedata.normalize('NFKC',self.read_delivery_title(frame)).replace('【','[').replace('】',']').strip()
        m=re.fullmatch(r'\[悬赏\]\[([一-龥]+)\]',title)
        lines=[t for _,t in ocr.read_lines(frame,(460,210,1250,345))]
        labels=[key for label,key in tracker_reader.NPC_BY_NAME.items() if any('完成任务' in t and label in t for t in lines)]
        body=''.join(lines)
        if not (m and self.core._submit_ready(frame) and len(labels)==1 and any(k in body for k in ('击败','击杀','消灭')) and re.search(r'[（(]完成[）)]',body) and not any(k in body for k in ('捕捉','捕获','收集'))):
            raise RuntimeError('任务详情的标题、击杀完成状态、NPC或交付按钮待核实')
        return [dict(name=m[1],npc=labels[0],_occurrence=1)]

    def open_entries(self, frame):
        pills=sorted(self.core.deliver_pills(frame),key=lambda p:p.y)
        if not pills:return []
        title=''.join(t for _,t in ocr.read_lines(frame,(0,535,950,610)))
        ids=[v for k,v in tracker_reader.NPC_BY_NAME.items() if k in title]
        if len(ids)!=1:
            header=[s.strip() for _,s in ocr.read_lines(frame,(250,530,750,680))]
            import re
            ids=['npc_zahuo'] if any(re.fullmatch(r'杂货店老板(?:\d+)?个任务',s) for s in header) else []
        if len(ids)!=1:raise RuntimeError('NPC标题未核实: '+title)
        rows=[]
        occurrence={}
        for p in pills:
            text=''.join(t for _,t in ocr.read_lines(frame,(p.x-385,p.y-27,p.x-8,p.y+30)))
            import re
            name=re.sub(r'[^一-龥]','',text).replace('岖逐矮人','驱逐矮人')
            if not name:
                # Same row only: some backgrounds defeat narrow-crop OCR.
                wide=ocr.read_lines(frame,(600,594,1490,860))
                parts=[t for y,t in wide if p.y-17<=y<=p.y+22]
                name=re.sub(r'[^一-龥]','',''.join(parts)).removesuffix('交付')
            if not name:raise RuntimeError('交付行名称为空')
            pair=(ids[0],name)
            occurrence[pair]=occurrence.get(pair,0)+1
            rows.append(dict(name=name,npc=ids[0],button=p,_occurrence=occurrence[pair]))
        return rows

    def _dialog_snapshot(self, item: dict[str, Any]):
        frame = self._open_npc_list(item["npc"])
        entries=self.open_entries(frame)
        if entries and entries[0]['npc']!=item['npc']:raise RuntimeError('清单NPC与任务不一致')
        pills=[e['button'] for e in entries];lines=[(e['button'].y,e['name']) for e in entries]
        matched=[e['button'] for e in entries if e['name']==item['name']]
        detail = ""
        if self.core.dialog_detail_open(frame):
            detail = self.read_delivery_title(frame)
        return frame, lines, matched, detail, len(pills)

    def prepare_delivery(self, item: dict[str, Any]) -> dict[str, Any]:
        frame, _lines, matched, detail, pill_count = self._dialog_snapshot(item)
        name = item["name"]
        if pill_count:
            occurrence = int(item.get("_occurrence", 1))
            # 交接文档第 5 条：以「交付」按钮定位任务行，跳过「进行中」，再打开详情核对完整标题。
            # 追踪栏任务名与 NPC 列表名的 OCR 常有差异（消灭矮人/伐木矮人），
            # 所以名字只做「排除进行中 + 挑最接近」的依据，最终以详情页标题为准。
            entries = [e for e in self.open_entries(frame) if "进行中" not in (e["name"] or "")]
            if not entries:
                raise RuntimeError(f"NPC 列表里没有可交付项（全是进行中或无 pill）: {name}")
            same = [e for e in entries if e["name"] == name]
            if 0 < occurrence <= len(same):
                # 同名任务按右栏扫描顺序与 NPC 列表一一配对，不能都点第一行。
                best = same[occurrence - 1]
            else:
                best = max(entries, key=lambda e: self._name_score(name, e["name"]))
            button = best["button"]
            matched = [e["button"] for e in entries]
            runlog_note = f"选择交付项: {best['name']}（追踪栏 {name}，匹配 {self._name_score(name, best['name']):.2f}）"
            try:
                import runlog
                runlog.step("交付", runlog_note, "state")
            except Exception:
                pass
            ready = {"kind":"pill", "point":[button.x + button.w//2, button.y + button.h//2]}
            # 同名任务按右栏扫描顺序配对 NPC 列表中对应的同名按钮。
            baseline = len(matched)
        else:
            if not self.detail_matches(name,detail) or not self.core._submit_ready(frame):
                raise RuntimeError(f"NPC 详情未正面核实可交付任务: {name}")
            ready = {"kind":"detail", "point":list(self.core.DLG_BTN_TAP)}
            baseline = 1
        if baseline < 1:
            raise RuntimeError(f"NPC 任务列表中没有可记录的名称基线: {name}")
        return {"npc":item["npc"], "name":name, "baseline":baseline, "npc_total":self.list_total(frame,item["npc"]), "button":ready}

    @staticmethod
    def _name_score(a: str, b: str) -> float:
        """两个任务名的字符命中率。OCR 会漏字，按命中率而不是严格相等比较。"""
        if not a or not b:
            return 0.0
        hits = sum(1 for ch in a if ch in b)
        return hits / max(len(a), len(b))

    @staticmethod
    def read_delivery_title(frame):
        return ''.join(text for _,text in ocr.read_lines(frame,(500,175,1200,220),scale=2))

    @staticmethod
    def detail_matches(name,text):
        """详情标题与任务名是否同一单。OCR 会漏字（獠牙之主→牙之主），
        所以按字符命中率 >= 0.5 判定，不做严格相等。"""
        import re, unicodedata
        value=''.join(unicodedata.normalize('NFKC',text).split()).replace('【','[').replace('】',']')
        match=re.fullmatch(r'(?:\[悬赏\])?\[([^\[\]]+)\]',value)
        actual=match.group(1) if match else value
        if not name or not actual:
            return False
        a=re.sub(r'[^一-龥]','',name); b=re.sub(r'[^一-龥]','',actual)
        if not a or not b: return False
        if a==b: return True
        # 追踪栏常显示简称（「蝴蝶」对应详情里的「野猪和蝴蝶」），
        # 只要一方完整包含另一方就算同一单；否则退回字符命中率。
        if a in b or b in a: return True
        return sum(1 for ch in a if ch in b) / max(len(a), len(b)) >= 0.5

    def delivery_cleared(self, item: dict[str, Any], receipt: dict[str, Any] | None = None) -> bool:
        """交付是否结束：只看 NPC 面板还有没有黄色「交付」标识。

        用户规则——不核对回执、不数条目：
            面板里还有黄色交付按钮（列表页 pill 或详情页可交付）→ 还没结束；
            一个都没有 → 已经提交完，退出面板即可。
        """
        frame = self.screen()
        if self.core.deliver_pills(frame):
            return False
        if self.core.dialog_detail_open(frame) and self.core._submit_ready(frame):
            return False
        return True

    def submit_delivery(self, item: dict[str, Any], receipt: dict[str, Any]) -> int:
        """把当前 NPC 面板里的待交付项交完，返回实际提交的数量。

        用户规则：交付完一项，后面的会自动补到第一行，所以同一个 NPC 的点击位置是固定的；
        这里不逐项匹配、也不核对任务名，只按「当前可见的黄色图标数」循环点那个固定位置。
        """
        self._delivery_context = dict(receipt)
        submitted = self.drain_remaining(item)
        self.leave_panel()          # 交付完必须关面板：对话框盖住追踪栏会让任务栏识别全错
        return submitted

    def leave_panel(self, attempts: int = 3) -> bool:
        """交付完成后退出 NPC 面板：没有可交付任务时找「离开」按钮点掉。

        实机 16:34：交完后人站在队长旁边，面板退成「东玄守卫队长3个任务」+「接受」按钮，
        dialog_detail_open / dialog_list_rows / deliver_pills 全是 False，面板一直盖住追踪栏，
        后续 scan 读出来全是「未知任务」。所以这里不靠那三个判据，直接找「离开」按钮。
        """
        for _ in range(attempts):
            frame = self.screen()
            if not (self.core.deliver_pills(frame) or self.core.dialog_detail_open(frame)):
                try:
                    if self.leave_if_no_submit(frame):     # OCR 找「离开」并点击
                        return True
                except Exception:
                    pass
                try:                                        # 兜底：右上角关闭
                    self.device.tap(self.core.DLG_CLOSE)
                    time.sleep(1.0)
                except Exception:
                    pass
                frame = self.screen()
                if not self.core.npc_panel_open(frame):
                    return True
            else:
                try:
                    self.device.tap(self.core.DLG_CLOSE)
                    time.sleep(1.0)
                except Exception:
                    pass
        self._note('面板未能关闭，任务栏可能仍被遮挡')
        return False

    def drain_remaining(self, item: dict[str, Any] | None = None, rounds: int = 8) -> int:
        """每一轮**重新进入 NPC 面板**，数黄色图标 N 个就循环点 N 遍；有补位继续，没有就结束。

        用户规则（2026-12-08）：面板有 2 个任务就循环完成 2 遍，第 3 遍再次查看面板——
        还有补位的继续循环，没有就结束。

        关键：交完一项后画面已经不是原来那个列表面板了（可能跳到详情页、面板会自己关掉），
        拿旧画面判断「面板已空」会误判少交（实测 16:00：数到 2 个图标只交出 1 个就收尾）。
        所以每轮都重新打开面板再数。
        """
        submitted = 0
        npc = (item or {}).get("npc")
        for round_no in range(1, rounds + 1):
            frame = None; open_error = None
            if npc:
                try:
                    frame = self._open_npc_list(npc)      # 重新进入面板，拿真实状态
                except Exception as exc:
                    open_error = exc
            if frame is None:
                frame = self.screen()
                if open_error is not None:
                    # 交完最后一项后面板会自己关掉、人也站在 NPC 旁边（聊天链接可能被顶走），
                    # 这时重进面板会失败。先看当前画面：确实没有可交付就结束，不要空转重试。
                    still = bool(self.core.deliver_pills(frame)) or (
                        self.core.dialog_detail_open(frame) and self.core._submit_ready(frame))
                    if not still:
                        self._note(f'第 {round_no} 轮：重进面板失败且画面已无可交付 → 结束（累计 {submitted}）')
                        return submitted
                    self._note(f'第 {round_no} 轮：重进面板失败但仍有可交付，重试（{open_error}）')
                    continue
            pills = sorted(self.core.deliver_pills(frame), key=lambda p: p.y)
            if not pills:
                if self.core.dialog_detail_open(frame) and self.core._submit_ready(frame):
                    self.device.tap(self.core.DLG_BTN_TAP)
                    time.sleep(1.5); submitted += 1
                    self._note(f'第 {round_no} 轮：详情页直接交付，累计 {submitted}')
                    continue
                self._note(f'第 {round_no} 轮：面板无黄色图标，结束（累计 {submitted}）')
                return submitted
            self._note(f'第 {round_no} 轮：面板 {len(pills)} 个图标 → 循环点 {len(pills)} 遍')
            point = (pills[0].x + pills[0].w // 2, pills[0].y + pills[0].h // 2)
            for i in range(len(pills)):
                f = self.screen()
                if self.core.dialog_detail_open(f):
                    if self.core._submit_ready(f):
                        self.device.tap(self.core.DLG_BTN_TAP)
                        time.sleep(1.5); submitted += 1
                        self._note(f'  第 {i+1} 遍：停在详情页，直接点交付（累计 {submitted}）')
                        continue
                if not self.core.deliver_pills(f):
                    self._note(f'  第 {i+1} 遍：当前画面已无图标，本轮结束、重新进面板再数')
                    break
                self.device.tap(point)
                try:
                    self.device.wait(lambda x: self.core.dialog_detail_open(x) and self.core._submit_ready(x), seconds=12)
                except RuntimeError:
                    self._note(f'  第 {i+1} 遍：没等到详情页，继续下一遍')
                    continue
                self.device.tap(self.core.DLG_BTN_TAP)
                time.sleep(1.5); submitted += 1
                self._note(f'  第 {i+1} 遍：已点交付（累计 {submitted}）')
        return submitted

    def _note(self, text: str) -> None:
        try:
            import runlog
            runlog.step('交付', text, 'state')
        except Exception:
            pass

    def confirm_delivery(self, item: dict[str, Any], receipt: dict[str, Any]) -> bool:
        name, npc, before = receipt["name"], receipt["npc"], receipt["baseline"]
        # 只接受同 NPC 列表正面减少一项；追踪栏空/缺失一律视为未知。
        self.core.wait(self.device, lambda f: not self.core.dialog_detail_open(f) and not self.core.deliver_pills(f), 15)
        frame, lines, matched, detail, pill_count = self._dialog_snapshot({"npc":npc,"name":name})
        if pill_count:
            after = sum(1 for row in lines if name == row[1])
            return after == before - 1
        total_before=receipt.get('npc_total')
        if total_before is not None and before==1 and not detail:
            return self.list_total(frame,npc)==total_before-1
        if detail:
            return False  # 另一详情或错字都不是交付回执
        return False

    def reconcile_delivery(self, pending: dict[str, Any]) -> bool:
        receipt = pending.get("receipt")
        if not receipt or receipt.get("npc") != pending.get("npc") or receipt.get("name") != pending.get("name"):
            return False
        # 重启后也必须访问原 NPC 的相关任务列表；可见追踪栏不参与补记。
        try:
            return self.confirm_delivery({"name":pending["name"],"npc":pending["npc"]}, receipt)
        except Exception:
            return False

def delivery_ready(row):
    # NPC must belong to this named reader row. Empty objective list is the
    # reader's explicitly confirmed replacement with a find-NPC objective.
    objs=row.get('objectives'); return bool(row.get('name') and row.get('npc') and
        row.get('objectives_complete') is True and isinstance(objs,list) and
        (objs or row.get('ready') is True) and all(isinstance(o,dict) and o.get('status')=='done' for o in objs))

