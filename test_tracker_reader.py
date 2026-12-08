import unittest
from unittest.mock import patch
import numpy as np
from tracker_reader import TrackerReader

class FakeFrame:
 def __init__(self):
  self.rgb=np.zeros((900,1600,3),dtype=np.uint8); self.yellow=set(); self.done=set(); self.template_hits={}
  self.texts={}
 def crop(self,box): return np.zeros((max(1,box[3]-box[1]),max(1,box[2]-box[0]),3),dtype=np.uint8)
 def text_lines(self,box,rel=80):
  idx=round((box[1]+3-236)/34.5); text=self.texts.get(idx)
  return [(box[1]+3,box[1]+20)] if text is not None else []
 def glyph_runs(self,box,rel=80):
  idx=round((box[1]+3-236)/34.5); return [(1,3),(10,12)] if idx in self.subs else [(1,3)]
 def red_text(self,box,ratio=.01): return round((box[1]-236)/34.5) in self.subs and round((box[1]-236)/34.5) not in self.yellow
 def yellow_text(self,box,ratio=.01): return round((box[1]-236)/34.5) in self.yellow
 def find(self,name,box,thr=.7,rel=None): return object() if name=="tracker_wancheng" and round((box[1]-236)/34.5) in self.done else None
class Tests(unittest.TestCase):
 def setup_frame(self,heads,subs,yellow=(),done=()):
  f=FakeFrame(); f.heads=heads; f.subs=set(subs); f.yellow=set(yellow); f.done=set(done); f.texts={**heads,**subs}
  lines=[(236+i*34.5+3,t) for i,t in f.texts.items()]
  return f,TrackerReader(lambda *_:lines)
 def test_two_unfinished_objectives_keep_each_scene(self):
  f,r=self.setup_frame({0:"双地图悬赏"},{1:"九里弹蜂（2/15）",2:"獠牙之主（0/20）"})
  with patch("tracker_reader._identify_monster",side_effect=[("九里弹蜂","yufeng"),("獠牙之主","bingshi")]):
   got=r.scan(f)
  self.assertEqual(len(got),1); item=got[0]
  self.assertEqual(item["objectives"],[{"monster":"九里弹蜂","scene":"yufeng","progress":{"current":2,"total":15},"status":"pending"},{"monster":"獠牙之主","scene":"bingshi","progress":{"current":0,"total":20},"status":"pending"}])
  self.assertEqual(item["scene"],"yufeng"); self.assertFalse(item["objectives_complete"])
 def test_completed_rows_retained_and_unknown_blocks_npc_ready(self):
  f,r=self.setup_frame({0:"野兽骚动"},{1:"九里弹蜂（15/15）",2:"目标进度无法识别" ,3:"找东玄守卫队长"},yellow=(3,),done=(1,))
  with patch("tracker_reader._identify_monster",side_effect=[("九里弹蜂","yufeng"),(None,None)]): got=r.scan(f)
  self.assertEqual(got[0]["objectives"][0]["status"],"done")
  self.assertEqual(got[0]["objectives"][1]["status"],"unknown")
  self.assertEqual(got[0]["npc"],"npc_dongxuan")
  self.assertIsNone(got[0]["objectives_complete"]); self.assertFalse(got[0]["ready"])
 def test_all_objectives_replaced_by_npc_is_terminal(self):
  f,r=self.setup_frame({0:"蓝怒雪兽"},{1:"找仙朵拉守卫队长"},yellow=(1,))
  got=r.scan(f); self.assertEqual(len(got),1)
  self.assertEqual(got[0]["npc"],"npc_xianduola"); self.assertTrue(got[0]["ready"]); self.assertTrue(got[0]["objectives_complete"]); self.assertEqual(got[0]["objectives"],[])
 def test_orphan_npc_hint_never_ready_or_bound(self):
  f,r=self.setup_frame({}, {0:"找仙朵拉守卫队长"},yellow=(0,))
  got=r.scan(f); self.assertEqual(len(got),1); self.assertFalse(got[0]["ready"]); self.assertIsNone(got[0]["objectives_complete"])
 def test_capture_is_excluded(self):
  f,r=self.setup_frame({0:"捕捉蝴蝶"},{1:"蝴蝶（0/1）"})
  with patch("tracker_reader._identify_monster",return_value=("蝴蝶","yufeng")): got=r.scan(f)
  self.assertEqual(got,[])
 def test_title_ocr_missing_but_red_target_with_counter_survives(self):
  f,r=self.setup_frame({}, {0:"獠牙之主（0/20）"})
  with patch("tracker_reader._identify_monster",return_value=("獠牙之主","bingshi")): got=r.scan(f)
  self.assertEqual(len(got),1); self.assertEqual(got[0]["name"],"未知任务")
  self.assertEqual(got[0]["objectives"][0]["scene"],"bingshi")
 def test_liveverify_0022_to_0024_and_a5_real_frames(self):
  from vision import Frame
  from tracker_reader import scan
  for p in ("runs/liveverify/20261207-171221-330179/0022-tracker.png","runs/liveverify/20261207-171221-330179/0023-tracker.png","runs/liveverify/20261207-171221-330179/0024-stop.png","runs/A5/20261207-172010/start.png"):
   rows=scan(Frame(p)); self.assertTrue(all("objectives" in row and "objectives_complete" in row for row in rows),p)
  a5=scan(Frame("runs/A5/20261207-172010/start.png"))
  scenes=[o["scene"] for row in a5 for o in row["objectives"] if o["status"]=="pending"]
  self.assertTrue(any(scene in ("yufeng","yunlu") for scene in scenes))
  self.assertTrue(all("objectives_complete" in row for row in a5))
 def test_before_npc_real_image_binds_blue_beast(self):
  from tracker_reader import scan
  from vision import Frame
  rows=scan(Frame("runs/A5/20261207-172010/before-npc.png"))
  item=next(x for x in rows if x["name"]=="蓝怒雪兽")
  self.assertEqual(item["npc"],"npc_xianduola")
  self.assertTrue(item["ready"]); self.assertTrue(item["objectives_complete"])
 def test_adjacent_task_npc_does_not_leak_and_live27_scene_stays_yufeng(self):
  from tracker_reader import scan
  from vision import Frame
  frame=Frame("runs/A5/20261207-172010/before-npc.png")
  rows=scan(frame)
  # The yellow NPC hint belongs to the immediately preceding blue-snow-beast task only.
  self.assertEqual(next(x for x in rows if x["name"]=="蓝怒雪兽")["npc"],"npc_xianduola")
  if len(rows)>1: self.assertTrue(all(x["npc"]!="npc_xianduola" for x in rows[:-1]))
  live=scan(Frame("probe/live-27.png"))
  quest=next(x for x in live if x["name"]=="捣乱的动物")
  self.assertEqual(quest["scene"],"yufeng")
if __name__=="__main__": unittest.main()