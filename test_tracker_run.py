"""tracker_run 离线 mock 回归；不创建 bounty.Device、不访问设备。"""
import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import tracker_run as tr

class FakeFrame: pass

class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
 def scan(self, rows): return patch.object(tr.tracker_reader,"scan",return_value=rows)

 def test_startup_always_fills_even_empty_tracker(self):
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  with self.scan([]): out=r.step(d,replenish=True)
  d.fill.assert_called_once_with(capacity=tr.MAX_ACTIVE); self.assertEqual(out["scanned"],0)

 def test_uncertain_fill_stops_before_scanning(self):
  d=Mock(); d.fill.side_effect=tr.tracker_board.UncertainReceipt("ambiguous"); r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  with self.assertRaises(tr.tracker_board.UncertainReceipt): r.step(d,replenish=True)
  d.fill.assert_called_once(); d.screen.assert_not_called()

 def test_fill_after_positive_delivery_always_reaches_board(self):
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.prepare_delivery.return_value={"name":"甲","npc":"npc_a","baseline":1,"button":{"point":[1,2]}}; d.confirm_delivery.return_value=True
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  # 用户规则：完成数 >= DRAIN_AT(3) 才交付，所以这里放 3 个可交付任务
  rows=[{"name":f"甲{i}","npc":"npc_a","scene":None,"ready":True,"objectives":[],"objectives_complete":True} for i in range(tr.DRAIN_AT)]
  with self.scan(rows): out=r.step(d,replenish=True)
  d.fill.assert_called_once_with(capacity=tr.MAX_ACTIVE); d.submit_delivery.assert_called_once(); self.assertEqual(out["delivered"],1)

 def test_empty_tracker_keeps_pending_unless_panel_cleared(self):
  state=Path(self.tmp.name)/"s.json"; pending={"name":"孤单","npc":"npc_a","receipt":{"name":"孤单","npc":"npc_a","baseline":1}}
  state.write_text(json.dumps({"delivered":[],"pending_delivery":pending}),encoding="utf-8")
  r=tr.TrackerRun(state); d=Mock(); d.delivery_cleared.return_value=False; d.fill.return_value="empty"; d.screen.return_value=FakeFrame()
  with self.scan([]): r.step(d,replenish=True)
  self.assertEqual(r.data["delivered"],[]); self.assertIsNotNone(r.data["pending_delivery"])

 def test_pending_confirmed_only_when_panel_has_no_pill_left(self):
  state=Path(self.tmp.name)/"s.json"; pending={"name":"孤单","npc":"npc_a","receipt":{"name":"孤单","npc":"npc_a","baseline":1}}
  state.write_text(json.dumps({"delivered":[],"pending_delivery":pending}),encoding="utf-8")
  r=tr.TrackerRun(state); d=Mock(); d.delivery_cleared.return_value=True; d.fill.return_value="empty"; d.screen.return_value=FakeFrame()
  with self.scan([]): r.step(d,replenish=True)
  self.assertEqual([x["name"] for x in r.data["delivered"]],["孤单"]); self.assertIsNone(r.data["pending_delivery"])

 def test_pending_reconciles_only_positive_npc_confirmation_then_refills(self):
  state=Path(self.tmp.name)/"s.json"; pending={"name":"同名","npc":"npc_a","receipt":{"name":"同名","npc":"npc_a","baseline":2}}
  state.write_text(json.dumps({"delivered":[],"pending_delivery":pending}),encoding="utf-8")
  r=tr.TrackerRun(state); d=Mock(); d.reconcile_delivery.return_value=True; d.fill.return_value="empty"; d.screen.return_value=FakeFrame()
  with self.scan([]): r.step(d,replenish=True)
  self.assertEqual(len(r.data["delivered"]),1); d.fill.assert_called_once_with(capacity=tr.MAX_ACTIVE)

 def test_same_name_occurrence_selection_uses_ordered_npc_rows(self):
  first=SimpleNamespace(x=1,y=10,w=8,h=8); second=SimpleNamespace(x=1,y=30,w=8,h=8)
  core=SimpleNamespace(CHAT_LINKS={"npc_a":"x"},close_board=Mock(),chat_teleport=Mock(),wait=Mock(return_value=FakeFrame()),dialog_list_rows=Mock(return_value=[1,2]),dialog_detail_open=Mock(return_value=False),DLG_LIST_BOX=(0,0,10,40),DLG_DETAIL_TITLE=(0,0,10,10),deliver_pills=Mock(return_value=[first,second]))
  adapter=tr.BountyDevice(device=Mock(),core=core)
  with patch.dict(tr.tracker_reader.NPC_BY_NAME,{"测试官":"npc_a"}),patch.object(tr.ocr,"read_lines",side_effect=[[(1,"测试官")],[(10,"同名")],[(30,"同名")],[(1,"测试官")],[(10,"同名")],[(30,"同名")],[(1,"2个任务")]]):
   receipt=adapter.prepare_delivery({"name":"同名","npc":"npc_a","_occurrence":2})
  self.assertEqual(receipt["baseline"],2); self.assertEqual(receipt["button"]["point"],[5,34])

 def test_same_name_can_be_submitted_again_after_fresh_scan(self):
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.prepare_delivery.side_effect=[{"name":"同名","npc":"npc_a","baseline":2,"button":{"point":[1,1]}},{"name":"同名","npc":"npc_a","baseline":1,"button":{"point":[2,2]}}]; d.confirm_delivery.return_value=True
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json"); row={"name":"同名","npc":"npc_a","scene":None,"ready":True,"objectives":[],"objectives_complete":True}
  # 用户规则：完成数 >= DRAIN_AT(3) 才交付；每次只提交一项。
  with self.scan([row]*tr.DRAIN_AT): first=r.step(d)
  self.assertEqual(first["delivered"],1)
  with self.scan([row]*tr.DRAIN_AT): second=r.step(d)
  self.assertEqual(second["delivered"],1); self.assertEqual([x["name"] for x in r.data["delivered"]],["同名","同名"])

 def _scene_rows(self, objs, name="甲"):
  return [{"name":name,"npc":None,"objectives_complete":False,
           "objectives":[dict(monster=m,scene=s,status=v,progress=p) for m,s,v,p in objs]}]

 def test_single_frame_unknown_does_not_switch_scene(self):
  # 实测 20261207-220841 22:12:32：九里弹蜂 12/15 被读成 unknown，
  # 旧逻辑当帧就判「本图没活」传送去冰石雪原。现在必须靠历史进度兜住。
  seq=[self._scene_rows([("九里弹蜂","yufeng","pending",{"current":12,"total":15}),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})]),
       self._scene_rows([("九里弹蜂","yufeng","unknown",None),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})]),
       self._scene_rows([("九里弹蜂","yufeng","pending",{"current":12,"total":15}),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})])]
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  for rows in seq:
   with self.scan(rows): r.step(d)
   d.travel.assert_not_called()

 def test_drain_submits_each_visible_icon_at_fixed_point(self):
  # 用户规则：数到 N 个黄色交付图标，就循环点同一个首行坐标 N 次（交付后自动补位到第一行），
  # 一轮点完再重新截图重数，不是 N+1。
  from tracker_delivery import DeliveryUI
  pill=lambda y: SimpleNamespace(x=1304,y=y,w=34,h=16)
  core=SimpleNamespace(deliver_pills=lambda f:[pill(620),pill(650),pill(680)],
                       dialog_detail_open=lambda f:False, _submit_ready=lambda f:True, DLG_BTN_TAP=(510,674))
  taps=[]
  class Dev:
   def tap(self,p): taps.append(p)
   def wait(self,predicate,seconds): return object()
  ui=DeliveryUI.__new__(DeliveryUI); ui.core=core; ui.device=Dev()
  ui.screen=lambda: object()          # DeliveryUI 基类没有 screen()，回放时由适配器提供
  with patch("tracker_delivery.time.sleep"):
   self.assertEqual(ui.drain_remaining(rounds=1),3)
  row_taps=[t for t in taps if t!=(510,674)]
  self.assertEqual(row_taps,[(1321,628)]*3)   # 3 次都点第一行图标中心，坐标固定

 def test_deliver_records_each_submitted_item(self):
  # 一次交付动作可能连交多项，账本必须逐项记录，否则 delivered 数对不上真实单数。
  d=Mock(); d.prepare_delivery.return_value={"name":"甲","npc":"npc_a","baseline":1,"button":{"point":[1,1]}}
  d.submit_delivery.return_value=3; d.delivery_cleared.return_value=True
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  r._deliver(d,{"name":"甲","npc":"npc_a"})
  self.assertEqual([x["name"] for x in r.data["delivered"]],["甲","甲","甲"])

 def test_confirmed_completion_switches_immediately(self):
  # 一级判据：本图目标全部明确完成（显示「完成」）→ 立刻转场，不等 30 秒。
  done=self._scene_rows([("九里弹蜂","yufeng","done",None),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})])
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  with self.scan(done): r.step(d)
  d.travel.assert_called_once_with("bingshi")

 def test_no_work_switches_immediately_no_thirty_second_wait(self):
  # 用户规则（2026-12-08）：取消 30 秒等待，每 3 秒读一次任务栏，本图没活立刻转场。
  rows=self._scene_rows([("九里弹蜂","yufeng","unknown",None),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})])
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  r.unknown_streak[("甲","九里弹蜂")]=tr.UNKNOWN_GIVEUP   # 这个目标已经读不出，视为没活
  with self.scan(rows): r.step(d)
  d.travel.assert_called_once_with("bingshi")            # 第一轮就走，不等 30 秒

 def test_travel_cooldown_blocks_only_immediate_repeat(self):
  # 只保留 6 秒防抖：刚转过场的同一时刻不再重复跳。
  rows=self._scene_rows([("九里弹蜂","yufeng","done",None),("冒险雪鼠","bingshi","pending",{"current":0,"total":15})])
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  clock=[1000.0]
  with patch.object(tr.time,"monotonic",lambda: clock[0]):
   with self.scan(rows): r.step(d)
   d.travel.assert_called_once_with("bingshi")
   clock[0]+=2.0                            # 2 秒后仍在冷却期
   with self.scan(rows): r.step(d)
   d.travel.assert_called_once()            # 没有第二次
   clock[0]+=tr.TRAVEL_COOLDOWN             # 冷却结束
   with self.scan(rows): r.step(d)
   self.assertEqual(d.travel.call_count,2)  # 冷却后允许再跳

 def test_empty_tracker_does_nothing(self):
  # 用户规则：没读到任务栏不做任何操作，继续每 3 秒检查。
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  with self.scan([]): out=r.step(d)
  self.assertTrue(out["holding"]); d.travel.assert_not_called()

 def test_battle_frame_never_decides_or_travels(self):
  d=Mock(); d.fill.return_value="accepted"; d.screen.return_value=FakeFrame(); d.current_scene.return_value="yufeng"
  r=tr.TrackerRun(Path(self.tmp.name)/"s.json")
  with patch.object(tr,"in_battle",return_value=True), self.scan(self._scene_rows([("九里弹蜂","yufeng","done",None)])):
   out=r.step(d)
  self.assertTrue(out["battle"]); self.assertEqual(out["delivered"],0); d.travel.assert_not_called()

 def test_npc_list_confirmation_needs_exact_one_item_decrease_and_nonempty_list(self):
  p1=SimpleNamespace(x=1,y=10,w=8,h=8); p2=SimpleNamespace(x=1,y=30,w=8,h=8)
  core=SimpleNamespace(CHAT_LINKS={"npc_a":"x"},close_board=Mock(),chat_teleport=Mock(),wait=Mock(return_value=FakeFrame()),dialog_list_rows=Mock(return_value=[1]),dialog_detail_open=Mock(return_value=False),DLG_LIST_BOX=(0,0,10,40),DLG_DETAIL_TITLE=(0,0,10,10),deliver_pills=Mock(return_value=[p1,p2]))
  adapter=tr.BountyDevice(device=Mock(),core=core); receipt={"name":"同名","npc":"npc_a","baseline":2,"button":{"point":[1,1]}}
  with patch.dict(tr.tracker_reader.NPC_BY_NAME,{"测试官":"npc_a"}),patch.object(tr.ocr,"read_lines",side_effect=[[(1,"测试官")],[(10,"同名")],[(30,"其他")]]):
   self.assertTrue(adapter.confirm_delivery({"name":"同名","npc":"npc_a"},receipt))
  core.deliver_pills.return_value=[]
  with patch.object(tr.ocr,"read_lines",return_value=[]): self.assertFalse(adapter.confirm_delivery({"name":"同名","npc":"npc_a"},receipt))

 def test_cli_wires_instance_four_to_isolated_state(self):
  root=Path(self.tmp.name)/"state"
  with patch.object(tr,"BountyDevice") as adapter,patch.object(tr,"TrackerRun") as runner,patch("builtins.print"):
   runner.return_value.run.return_value={}; self.assertEqual(tr.main(["--index","4","--state-root",str(root),"--max-steps","1"]),0)
  adapter.assert_called_once_with(4); runner.assert_called_once_with(root/"ld-4"/"state.json",target=50)

 def test_entry_contains_no_combat_calls(self):
  source=Path(tr.__file__).read_text(encoding="utf-8")
  self.assertNotIn("finish_objectives(",source); self.assertNotIn("fight(",source); self.assertNotIn("leave_battle(",source)

class NPCReplayTests(unittest.TestCase):
 def test_dongxuan_npc_dialog_clicks_verified_view_tasks_then_waits_list(self):
  from tracker_delivery import DeliveryUI
  pill=SimpleNamespace(x=1304,y=620,w=34,h=16)
  import numpy as np
  class Frame(FakeFrame):
   def crop(self,box): return np.zeros((box[3]-box[1],box[2]-box[0],3),dtype=np.uint8)
  dialog=Frame(); listing=Frame(); tapped=[]
  core=SimpleNamespace(CHAT_LINKS={'npc_dongxuan':'x'},close_board=Mock(),deliver_pills=Mock(side_effect=lambda f:[pill] if f is listing else []),dialog_detail_open=Mock(return_value=False),chat_visible=Mock(return_value=True),SCENE_HUD_BOX=(0,0,10,10),chat_spot=Mock(return_value=(1,2)))
  class Dev:
   def screen(self): return dialog
   def tap(self,p): tapped.append(p)
   def wait(self,predicate,seconds): self.wait_predicate=predicate; return listing
  class Adapter(DeliveryUI):
   def __init__(self): self.core=core;self.device=Dev();self.events=[]
   def screen(self): return dialog
   def route_event(self,*a,**k): self.events.append((a,k))
  adapter=Adapter()
  def read_lines(frame,box,**kwargs):
   if frame is dialog and box==(260,560,700,690): return [(615,'东玄守卫队长')]
   if frame is dialog and box==(920,625,1240,700): return [(643,'查看任务与兑换奖励')]
   if frame is listing:return [(620,'光舞幻蝶')]
   return []
  def words(image): return [('查看',300,54,60,60),('任务',360,54,60,60),('与',420,54,55,60),('兑换',475,54,60,60),('奖励',535,54,60,60)]
  with patch.object(tr.ocr,'read_lines',side_effect=read_lines),patch.object(tr.ocr,'ocr_words',side_effect=words):
   result=adapter._open_npc_list('npc_dongxuan')
  self.assertIs(result,listing);self.assertEqual(len(tapped),1);self.assertTrue(adapter.device.wait_predicate(listing));self.assertEqual(tapped[0],(974,639))

 def test_multiline_names(self):
  from vision import Frame
  frame=Frame(Path(__file__).resolve().parent/'runs/liveverify/20261207-180940-557181/0026-stop.png')
  entries=tr.BountyDevice(device=object()).open_entries(frame)
  self.assertEqual([(e['npc'],e['name']) for e in entries],[('npc_jingling',n) for n in ('麻布老虎','驱逐矮人','环保使者')])

 def test_repeated_ready_names_get_ordered_occurrences(self):
  from vision import Frame
  first=SimpleNamespace(x=1304,y=620,w=34,h=16); second=SimpleNamespace(x=1304,y=680,w=34,h=16)
  frame=FakeFrame()
  core=SimpleNamespace(deliver_pills=Mock(return_value=[first,second]))
  adapter=tr.BountyDevice(device=object(),core=core)
  with patch.dict(tr.tracker_reader.NPC_BY_NAME,{'东玄守卫队长':'npc_dongxuan'}),patch.object(tr.ocr,'read_lines',side_effect=[[(550,'东玄守卫队长')],[(620,'光舞幻蝶')],[(680,'光舞幻蝶')]]):
   entries=adapter.open_entries(frame)
  self.assertEqual([e['_occurrence'] for e in entries],[1,2])

class FieldChoiceTests(unittest.TestCase):
 def row(self,a,b):
  return dict(name='蜂和雪鼠',npc='npc_xianduola',ready=True,objectives_complete=True,scene='wrong',objectives=[dict(monster=m,scene=s,progress=None,status=v) for m,s,v in [('九里弹蜂','yufeng',a),('冒险雪鼠','bingshi',b)]])
 def test_both_starts(self):
  for here,other in [('yufeng','bingshi'),('bingshi','yufeng')]:
   with self.subTest(here=here):
    row=self.row('pending','pending');self.assertEqual(tr.field_target([row],here)['scene'],here)
    for obj in row['objectives']:
     if obj['scene']==here: obj['status']='done'
    self.assertEqual(tr.field_target([row],here)['scene'],other);self.assertFalse(tr.delivery_ready(row))
 def test_delivery_gates(self):
  row=self.row('done','done');self.assertTrue(tr.delivery_ready(row));self.assertIsNone(tr.field_target([row],'bingshi'))
  for other in [dict(row,npc=None),dict(row,name=''),dict(row,objectives_complete=None),self.row('unknown','done'),self.row('done','pending')]: self.assertFalse(tr.delivery_ready(other))
  self.assertTrue(tr.delivery_ready(dict(row,objectives=[])))
  self.assertFalse(tr.delivery_ready(dict(row,objectives=[],ready=False)))


if __name__=="__main__": unittest.main()
