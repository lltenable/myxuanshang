import unittest
from unittest.mock import Mock,patch
import tracker_board as tb
class Compound(unittest.TestCase):
 def test_multi(self):
  for text,ok in [('捕捉伐木矮人0/1．捕捉巨峰神子0/1',True),('捕捉蝴蝶0/1·捕捉苍蝇老',False),('捕捉蝴蝶0/1·击败老虎0/1',False),('收集野猪牙0/20',False),('收集野猪肉0/20',False),('收集普通石块0/20',True)]:self.assertEqual(tb._excluded_requirements([text]),ok)
 def test_board_row_count_decides_accepted(self):
  # 用户规则：接取后榜单行数减少 = 接到了。
  from contextlib import ExitStack
  d=Mock()
  def accept(device,frame,before_accept,candidate_rows):before_accept({'name':'q'});return {'name':'q'}
  with ExitStack() as ctx:
   for n in ('open_board','close_board'):ctx.enter_context(patch.object(tb.bounty,n))
   ctx.enter_context(patch.object(tb.bounty,'board_open',return_value=True))
   ctx.enter_context(patch.object(tb,'_eligible_rows',return_value=([1],[1],0)))
   ctx.enter_context(patch.object(tb.bounty,'accept',side_effect=accept))
   ctx.enter_context(patch.object(tb,'list_edges',return_value=1))
   ctx.enter_context(patch.object(tb,'edge_delta',return_value=0))
   ctx.enter_context(patch.object(tb.bounty,'board_rows',side_effect=[[1,2,3],[1,2]]))
   self.assertEqual(tb.fill(d,capacity=1,prepared=True),'accepted')

 def test_board_row_count_unchanged_means_full(self):
  # 行数没变 = 游戏拒绝接取（接满了），返回 full 而不是继续空转。
  from contextlib import ExitStack
  d=Mock()
  def accept(device,frame,before_accept,candidate_rows):before_accept({'name':'q'});return {'name':'q'}
  with ExitStack() as ctx:
   for n in ('open_board','close_board'):ctx.enter_context(patch.object(tb.bounty,n))
   ctx.enter_context(patch.object(tb.bounty,'board_open',return_value=True))
   ctx.enter_context(patch.object(tb,'_eligible_rows',return_value=([1],[1],0)))
   ctx.enter_context(patch.object(tb.bounty,'accept',side_effect=accept))
   ctx.enter_context(patch.object(tb,'list_edges',return_value=1))
   ctx.enter_context(patch.object(tb,'edge_delta',return_value=0))
   ctx.enter_context(patch.object(tb.bounty,'board_rows',side_effect=[[1,2,3],[1,2,3]]))
   self.assertEqual(tb.fill(d,capacity=1,prepared=True),'full')

 def test_unconfirmed_exclusions_do_not_stop_filling(self):
  # 无法逐行确认「哪些是纯捕捉」时不再收手：不刷新，但把可见行全交给 accept 继续接。
  from contextlib import ExitStack
  d=Mock()
  def accept(device,frame,before_accept,candidate_rows):before_accept({'name':'q'});return {'name':'q'}
  with ExitStack() as ctx:
   for n in ('open_board','close_board'):ctx.enter_context(patch.object(tb.bounty,n))
   ctx.enter_context(patch.object(tb.bounty,'board_open',return_value=True))
   ctx.enter_context(patch.object(tb,'_eligible_rows',side_effect=[([1],[],1),([1],[1],0)]))
   ctx.enter_context(patch.object(tb.bounty,'accept',side_effect=accept))
   ctx.enter_context(patch.object(tb,'list_edges',return_value=1))
   ctx.enter_context(patch.object(tb,'edge_delta',return_value=0))
   ctx.enter_context(patch.object(tb.bounty,'board_rows',side_effect=[[1,2],[1,2]])
)
   ctx.enter_context(patch.object(tb,'confirmed_exclusions',return_value=False))
   refresh=ctx.enter_context(patch.object(tb.bounty,'refresh_board'))
   tb.fill(d,capacity=2,prepared=True)
  refresh.assert_not_called()
