import unittest
from types import SimpleNamespace as Obj
from camera_sim import simulate,examples
from trip_health import collect,summary


class Simulation(unittest.TestCase):
  def test_curves(self):
    runs=examples()
    self.assertEqual(len(runs),48)
    for s in runs:
      pts=s["points"]
      self.assertEqual(pts[-1][1],0)
      self.assertEqual(pts[0][2],s["start"])
      self.assertTrue(all(a[1]>=b[1] and a[2]>=b[2]>=s["target"] for a,b in zip(pts,pts[1:])))
      self.assertTrue(all(-s["peak"]<=r[3]<=0 for r in pts))
      self.assertEqual(s["at"]>s["target"],s["state"]=="미도달")
      self.assertEqual(s["reached"]>=30,s["state"]=="여유 확보")

  def test_late(self):
    self.assertEqual(simulate(90,60,100)["state"],"미도달")
    self.assertEqual(simulate(90,60,200)["state"],"여유 부족")
    self.assertEqual(simulate(90,60,400)["at"],60)
    self.assertEqual(simulate(90,60,5)["at"],90)
    self.assertAlmostEqual(simulate(90,60,400,2)["required"]-simulate(90,60,400)["required"],25)

  def test_invalid(self):
    for args in ((80,80,100),(90,50,-1),(90,60,100,1,0),(float("nan"),40,200)):
      with self.assertRaises(ValueError):
        simulate(*args)

  def test_method(self):
    s=Obj(steerRatio=15,cumLagMs=1,lateralControlMethod=3)
    self.assertEqual(summary([{"health":collect("controlsState",s)}])["methods"],["토크"])
    s.lateralControlMethod=7
    self.assertFalse(summary([{"health":collect("controlsState",s)}])["methods"])
