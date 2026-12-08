import unittest
from unittest.mock import Mock,patch
import tracker_board as tb
class Compound(unittest.TestCase):
 def test_multi(self):
  for text,ok in [('捕捉伐木矮人0/1．捕捉巨峰神子0/1',True),('捕捉蝴蝶0/1·捕捉苍蝇老',False),('捕捉蝴蝶0/1·击败老虎0/1',False),('收集野猪牙0/20',False),('收集野猪肉0/20',False),('收集普通石块0/20',True)]:self.assertEqual(tb._excluded_requirements([text]),ok)
 def test_partial_requires_verified_hud(self):
  from contextlib import ExitStack
  for fail in (False,True):
   d=Mock();f=d.screen.return_value;d.wait.side_effect=RuntimeError('HUD未核实') if fail else None
   def accept(device,frame,before_accept,candidate_rows):before_accept({'name':'q'});return {'name':'q'}
   with ExitStack() as ctx:
    for n in ('open_board','close_board'):ctx.enter_context(patch.object(tb.bounty,n))
    ctx.enter_context(patch.object(tb.bounty,'board_open',return_value=True));ctx.enter_context(patch.object(tb,'_eligible_rows',side_effect=[([1],[1],0),([1],[],1)]));ctx.enter_context(patch.object(tb.bounty,'accept',side_effect=accept));ctx.enter_context(patch.object(tb,'list_edges',return_value=1));ctx.enter_context(patch.object(tb,'edge_delta',side_effect=[0,1]));ctx.enter_context(patch.object(tb,'confirmed_exclusions',return_value=False));refresh=ctx.enter_context(patch.object(tb.bounty,'refresh_board'))
    if fail:
     with self.assertRaises(RuntimeError):tb.fill(d,capacity=2,prepared=True)
    else:self.assertEqual(tb.fill(d,capacity=2,prepared=True),'accepted')
    refresh.assert_not_called();d.wait.assert_called_once()
