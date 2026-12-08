import unittest
from unittest.mock import Mock,patch
from vision import Frame
import tracker_board as tb
class Exclusions(unittest.TestCase):
 def test_four_rows_with_detail_validation(self):
  board=Frame('runs/scroll-audit/20261207-204134/board.png'); entries,eligible,_=tb._eligible_rows(board);self.assertEqual((len(entries),len(eligible)),(4,1));real=tb.ocr.read_lines
  for title,parts,want in [('悬赏野猪牙',['收集野猪牙0/20'],False),('悬赏野猪肉',['收集野猪牙0/20'],False),('悬赏野猪牙',['收集野猪牙0/20','击败野猪0/1'],False),('悬赏野猪牙',[],False)]:
   with self.subTest(title=title,parts=parts):
    def lines(f,box,**kwargs):
     if box==tb.bounty.DETAIL_HEAD:return [(180,title)]
     if box==tb.bounty.DETAIL_REQ:return [(550,s) for s in parts]
     return real(f,box)
    with patch.object(tb.bounty,'select_row',return_value=board),patch.object(tb.ocr,'read_lines',side_effect=lines):self.assertEqual(tb.confirmed_exclusions(Mock(),board,entries,[]),want)
  def test_candidate_rows_are_not_reverified(self):
   # 候选行本来就可接，不该再被要求「证明自己是纯捕捉」；只有非候选行需要确认。
   board=Frame('runs/scroll-audit/20261207-204134/board.png'); entries,eligible,_=tb._eligible_rows(board)
   with patch.object(tb, '_excluded_requirements', return_value=True):
    self.assertTrue(tb.confirmed_exclusions(Mock(),board,entries,entries))
 def test_no_retry_on_refresh_timeout(self):
  d=Mock();frame=Mock(); d.screen.return_value=frame
  with patch.object(tb.bounty,'open_board'),patch.object(tb,'_ensure_board',return_value=frame),patch.object(tb,'_eligible_rows',return_value=([1],[],1)),patch.object(tb,'confirmed_exclusions',return_value=True),patch.object(tb.bounty,'refresh_board',side_effect=RuntimeError('no receipt')) as refresh:
   with self.assertRaises(RuntimeError):tb.fill(d,prepared=True)
   refresh.assert_called_once_with(d)
