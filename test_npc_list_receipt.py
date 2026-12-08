from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from tracker_run import BountyDevice
from vision import Frame
class ListReceipt(unittest.TestCase):
 def test_real_list_and_wrong_npc(self):
  d=BountyDevice(device=object()); f=Frame(Path(__file__).parent/'runs/liveverify/20261207-202630-816768/0003-stop.png'); self.assertEqual(d.list_total(f,'npc_dongxuan'),7); self.assertIsNone(d.list_total(f,'npc_jingling')); self.assertIsNone(d.list_total(object(),'npc_dongxuan'))
 def test_positive_delta_required(self):
  d=BountyDevice(device=Mock(),core=Mock()); r=dict(name='还是光舞幻蝶',npc='npc_dongxuan',baseline=1,npc_total=8)
  for total,expected in [(7,True),(8,False),(None,False),(6,False)]:
   with patch.object(d,'_dialog_snapshot',return_value=(object(),[],[],'',0)),patch.object(d,'list_total',return_value=total): self.assertEqual(d.confirm_delivery(r,r),expected)
