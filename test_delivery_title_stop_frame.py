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
  # 名称核对已放宽（交接文档：追踪栏简称 vs 详情全名，名字不阻断交付）：
  # 一方完整包含另一方、或字符命中率 >= 0.5 都算同一单。
  names=('还是光舞幻蝶','又是光舞幻蝶','光舞幻蝶')
  for actual in names:
   for expected in names:
    self.assertTrue(DeliveryUI.detail_matches(expected,'[悬赏]['+actual+']'),(expected,actual))
  self.assertFalse(DeliveryUI.detail_matches('还是光舞幻蝶','[悬赏][冰凝结晶]'))
  self.assertTrue(DeliveryUI.detail_matches(names[0],'[悬赏][还是光舞幻]'))  # OCR 漏一个字仍算命中
