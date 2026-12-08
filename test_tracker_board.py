import unittest
from unittest.mock import patch, ANY
import tracker_board as tb

class Frame:
    def __init__(self, tag="frame"): self.tag=tag; self.rgb=__import__('numpy').zeros((900,1600,3),dtype='uint8')
    def crop(self, box): return self.rgb[box[1]:box[3],box[0]:box[2]]
    def ui(self,*a): return True
    def green(self,*a): return True
class FakeDevice:
    def __init__(self, frames=()): self.frames=list(frames); self.taps=[]
    def screen(self): return self.frames.pop(0) if self.frames else Frame()
    def tap(self, point): self.taps.append(point)

class BoundaryTests(unittest.TestCase):
    def test_uses_bounty_links_helpers_and_empty_board_close(self):
        d=FakeDevice()
        with patch.object(tb.bounty,"chat_ready") as ready,patch.object(tb.bounty,"open_board",return_value=Frame()) as op,patch.object(tb.bounty,"close_board") as close,patch.object(tb,"_read_feedback",return_value=""),patch.object(tb.bounty,"board_open",return_value=True),patch.object(tb,"_eligible_rows",return_value=([],[],0)):
            self.assertIs(tb.LINKS,tb.bounty.CHAT_LINKS)
            self.assertEqual(tb.fill(d),"empty")
            ready.assert_called_once_with(d);op.assert_called_once_with(d);close.assert_called_once_with(d)

    def exercise_receipt(self, changes, baseline=True, capacity=1):
        from contextlib import ExitStack
        import numpy as np
        device=FakeDevice(); device.frame=Frame(); device.screen=lambda: device.frame
        def accept(d, frame, before_accept=None, candidate_rows=None):
            self.assertEqual(candidate_rows, [1])
            q={'name':'q'}
            if baseline: before_accept(q)
            if next(sequence):
                x=340+accept_mock.call_count*28
                d.frame.rgb[210:490,x:x+8,:]=255
            return q
        sequence=iter(changes)
        with ExitStack() as ctx:
            for name in ('chat_ready','open_board','close_board'):ctx.enter_context(patch.object(tb.bounty,name))
            ctx.enter_context(patch.object(tb,'_eligible_rows',return_value=([1],[1],0)))
            accept_mock=ctx.enter_context(patch.object(tb.bounty,'accept',side_effect=accept))
            with patch.object(tb.bounty,'tracker_free_rows',side_effect=AssertionError('right tracker must not be used')):
                result=tb.fill(device,capacity=capacity)
            return result,accept_mock.call_count

    def test_unchanged_after_click_means_full(self):
        self.assertEqual(self.exercise_receipt([False]),('full',1))

    def test_zero_tracker_space_still_attempts_accept(self):
        self.assertEqual(self.exercise_receipt([True]),('accepted',1))

    def test_missing_baseline_stops_without_retry(self):
        with self.assertRaises(tb.UncertainReceipt):self.exercise_receipt([True],baseline=False)

    def test_reconfirms_board_before_each_accept(self):
        self.assertEqual(self.exercise_receipt([True,True],capacity=2),('accepted',2))

    def test_ineligible_only_board_uses_verified_refresh(self):
        d=FakeDevice([Frame("refresh-confirm"),Frame("after-refresh")])
        with patch.object(tb.bounty,"chat_ready"),patch.object(tb.bounty,"open_board",return_value=Frame()),patch.object(tb.bounty,"close_board"),patch.object(tb.bounty,"board_open",return_value=True),patch.object(tb,"_read_feedback",return_value=""),patch.object(tb,"_eligible_rows",side_effect=[([("capture",)],[],1),([],[],0)]),patch.object(tb,"confirmed_exclusions",return_value=True),patch.object(tb.bounty,"refresh_board") as refresh:
            self.assertEqual(tb.fill(d),"empty");refresh.assert_called_once_with(d)

    def test_second_attempt_unchanged_stops_filling(self):
        self.assertEqual(self.exercise_receipt([True,False],capacity=2),('full',2))

if __name__=="__main__":unittest.main()