import os
from pathlib import Path
import unittest
from stop_lab import S,brake_replay,inputs,load,simulate


class Lab(unittest.TestCase):
  def test_observations(self):
    self.assertTrue(brake_replay(0)[0]["closing"])
    self.assertFalse(brake_replay(2)[0]["closing"])
    self.assertTrue(brake_replay(12)[0]["lost"])
    self.assertFalse(brake_replay(11))

  def test_trace(self):
    for i in range(700):
      a=inputs(0,i)
      b=inputs(0,i+1)
      self.assertAlmostEqual((a.wheel+b.wheel)*.005,a.gap-b.gap,places=5)
    self.assertAlmostEqual(b.gap,3.)
    self.assertEqual(inputs(5,250).ego,0)
    self.assertGreater(inputs(5,250).wheel,0)

  @unittest.skipUnless(os.getenv("STOP_SOURCES"),"three pinned sources required")
  def test_original_transitions(self):
    f=load(Path(os.environ["STOP_SOURCES"]))
    def run(i):
      return [s for x,s in simulate(f,i)]
    self.assertEqual(run(0)[300],(S.stopping,)*3)
    self.assertEqual(run(2)[-1],(S.pid,)*3)
    self.assertEqual(run(6)[20],(S.pid,S.stopping,S.pid))
    self.assertEqual(run(7)[420],(S.stopping,S.pid,S.pid))
    self.assertEqual(run(1),run(5))
    self.assertEqual(run(1)[567][0],S.stopping)
    a=run(8)
    self.assertEqual(sum(u[0]!=v[0] for u,v in zip(a,a[1:])),21)
