import unittest
from pathlib import Path
from tracker_run import BountyDevice
from vision import Frame
class StartupDetail(unittest.TestCase):
 def test_both_stop_frames(self):
  dev=BountyDevice(device=object())
  for fn in ('0001-start.png','0002-stop.png'):
   with self.subTest(fn=fn):
    frame=Frame(Path(__file__).parent/'runs/liveverify/20261207-202305-741198'/fn)
    self.assertEqual(dev.current_delivery_entries(frame),[dict(name='还是光舞幻蝶',npc='npc_dongxuan',_occurrence=1)])
