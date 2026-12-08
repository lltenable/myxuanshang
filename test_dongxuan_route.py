import unittest
from unittest.mock import Mock, patch
from tracker_run import BountyDevice

class RouteTests(unittest.TestCase):
 def route(self,start):
  core=Mock();core.CHAT_LINKS={'npc_dongxuan':'x'};core.SCENE_HUD_BOX=(0,0,1,1);core.deliver_pills.side_effect=lambda f:f.startswith('panel');core.dialog_detail_open.return_value=False;core.chat_visible.side_effect=lambda f:f in ('city','field');core.chat_spot.side_effect=lambda f,k:(1,1) if f=='field' else (2,2)
  d=Mock();d.screen.return_value=start; ticks=iter(['city','city','panel_ok']);d.wait.side_effect=lambda predicate,seconds:next(f for f in ticks if predicate(f));a=BountyDevice(device=d,core=core)
  text={'field':'玉蜂林','city':'东玄城','panel_ok':'东玄守卫队长','panel_wrong':'精灵治安官'}
  with patch('tracker_delivery.ocr.read_lines',side_effect=lambda f,b:[(0,text[f])]):
   if start=='panel_wrong':
    with self.assertRaises(RuntimeError):a._open_npc_list('npc_dongxuan')
   else:self.assertEqual(a._open_npc_list('npc_dongxuan'),'panel_ok')
  return [c.args[0] for c in d.tap.call_args_list]
 def test_cross_city(self):self.assertEqual(self.route('field'),[(1,1),(2,2)])
 def test_same_city(self):self.assertEqual(self.route('city'),[(2,2)])
 def test_correct_panel(self):self.assertEqual(self.route('panel_ok'),[])
 def test_wrong_panel(self):self.assertEqual(self.route('panel_wrong'),[])
