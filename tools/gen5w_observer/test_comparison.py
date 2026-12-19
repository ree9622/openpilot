import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import personal_review
from torque_replay import controllers,run


class Comparison(unittest.TestCase):
  def test_ledger(self):
    with TemporaryDirectory() as tmp:
      groups=personal_review.make(Path(tmp)/"items.csv")
      self.assertEqual(sum(groups.values()),46)
      self.assertEqual(groups["현행 유지"],4)

  def test_activation(self):
    cls=controllers()
    self.assertEqual(run(cls,"저속",1,0,10),run(cls,"저속",0,0,10))
    self.assertGreater(run(cls,"완만한 전환",1,0,10)[2],200)
    self.assertEqual(run(cls,"완만한 전환",0,0,10)[2],0)

  def test_noise(self):
    cls=controllers()
    plain=run(cls,"목표 잡음",0,0)
    both=run(cls,"목표 잡음",1,1)
    self.assertGreater(both[1]/plain[1],4)
    self.assertLess(both[0],plain[0])

  def test_route(self):
    from shapely.geometry import LineString
    from curve_cameras import previous,curves
    r=180
    line=LineString([(r*math.sin(i/r),r*(1-math.cos(i/r))) for i in range(-160,1)]+[(80,0)])
    end=LineString([(80,0),(460,0)])
    roads={"a":(line,"103","테스트로","ground",0,1),"b":(end,"103","테스트로","ground",1,2)}
    path,begin,exit,radius,d=previous(roads,{1:["a"]},"b",30)
    self.assertEqual(path,["b","a"])
    self.assertAlmostEqual(radius,r,delta=.2)
    self.assertAlmostEqual(d,110,delta=21)
    self.assertIsNone(previous(roads,{1:["a"]},"b",350))
    self.assertIsNone(previous(roads,{1:["a","a"]},"b",30))
    self.assertEqual(list(curves(end,400)),[])
    roads["b"]=(end,"103","테스트로","bridge",1,2)
    self.assertIsNone(previous(roads,{1:["a"]},"b",30))
