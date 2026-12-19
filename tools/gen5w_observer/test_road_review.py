import csv
import math
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from trip_demo import generate
from trip_priority import episodes
from trip_health import collect
from types import SimpleNamespace as Obj


class Report(unittest.TestCase):
  def test_braking(self):
    def sample(i,a):
      return dict(elapsed_ms=i*500,gps={},health=dict(speed_kph=47,accel=a,brake=i==2,gas=False))
    data=[sample(i,a) for i,a in enumerate([0,-2,-3,-2,0,-4,0,-3,-2])]
    e,n=episodes(data)
    self.assertEqual((n,len(e)),(9,2))
    self.assertEqual(e[0]["context"],"브레이크 입력 있음")
    self.assertEqual(e[1]["start_s"],3.5)
    self.assertEqual(episodes([sample(1,-3),sample(3,-3)])[0],[])
    self.assertEqual(episodes([dict(gps={},elapsed_ms=0)]),([],0))

  def test_collect(self):
    h=collect("carState",Obj(steeringAngleDeg=1,vEgo=15,aEgo=-3.1,brakePressed=True,gasPressed=False,steeringPressed=False))
    self.assertEqual((h["accel"],h["gas"],h["brake"]),(-3.1,False,True))

  def test_summary(self):
    with TemporaryDirectory() as tmp:
      p=Path(tmp)
      report=generate(p)
      q=report["priority"]
      self.assertEqual([e["priority"] for e in q["items"]][:2],[1,1])
      self.assertEqual(q["braking"][0]["start_s"],42)
      self.assertIn("단속 후보 관측",q["items"][1]["detail"])
      self.assertIn("주행 종합 검토",(p/"example.report.md").read_text(encoding="utf8"))


class Geometry(unittest.TestCase):
  def test_known_shapes(self):
    from road_curves import radii
    import numpy as np
    from shapely.geometry import LineString
    lines=[LineString([(r*math.sin(i/r),r*math.cos(i/r)) for i in range(151)]) for r in (80,200,600)]
    lines+=[LineString([(0,0),(150,0)]),LineString([(0,0),(10,0)])]
    result=radii(np.array(lines))
    self.assertEqual(len(result),3)
    for (_,r,_),expected in zip(result,(80,200,600)):
      self.assertAlmostEqual(r,expected,delta=.1)
