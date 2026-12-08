import unittest
from vision import Frame
import tracker_board as tb
class Replay(unittest.TestCase):
 def test_185752_has_one_kill_candidate(self):
  f=Frame('runs/liveverify/20261207-185752-984408/0002-stop.png'); entries,eligible,skipped=tb._eligible_rows(f)
  self.assertEqual(len(entries),4);self.assertEqual(len(eligible),1);self.assertEqual(eligible[0][0],384);self.assertEqual(skipped,3)
if __name__=='__main__':unittest.main()
