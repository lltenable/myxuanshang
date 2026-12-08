import unittest
from pathlib import Path
from tracker_delivery import DeliveryUI
from vision import Frame

class DetailTitleReplay(unittest.TestCase):
 def test_stop_frame(self):
  frame=Frame(Path(__file__).parent/'runs/liveverify/20261207-202007-447381/0004-stop.png')
  title=DeliveryUI.read_delivery_title(frame)
  self.assertTrue(DeliveryUI.detail_matches('还是光舞幻蝶',title),title)
 def test_full_names(self):
  names=('还是光舞幻蝶','又是光舞幻蝶','光舞幻蝶')
  for actual in names:
   for expected in names:
    self.assertEqual(DeliveryUI.detail_matches(expected,'[悬赏]['+actual+']'),expected==actual)
  self.assertFalse(DeliveryUI.detail_matches(names[0],'[悬赏][还是光舞幻]'))
