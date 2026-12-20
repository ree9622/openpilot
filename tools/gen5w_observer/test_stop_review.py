import math
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock
from stop_review import analyze,StopCapture
from wheel_review import analyze as wheel
from command_compare import curve
import numpy as np


def scenario():
  return [[i*100,.7,0,False,i>=10,False,True,False,7,True,7-i*.07,0,True,0,"pid",-.1,-.1,-.2,True,True] for i in range(13)]


class Stop(unittest.TestCase):
  def test_stop_settings(self):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from trip_health import settings
    with TemporaryDirectory() as folder:
      root=Path(folder)
      (root/"StoppingDist").write_text("52")
      (root/"StoppingDistAdj").write_text("1")
      self.assertEqual(settings(root),dict(stop_distance_m=5.2,stop_adj=1))

  def test_brake(self):
    s=scenario()
    e=analyze([{"slow":s[:6]},{"slow":s[6:]}])["events"]
    self.assertEqual(len(e),1)
    self.assertTrue(e[0]["closing"])
    self.assertIn("계기판",e[0]["detail"])
    self.assertEqual(e[0]["t"],1)

  def test_loss(self):
    s=scenario()
    s[9][9:12]=[False,None,None]
    self.assertTrue(analyze([{"slow":s}])["events"][0]["lost"])
    s[9][9]=None
    self.assertFalse(analyze([{"slow":s}])["events"][0]["lost"])

  def test_exclusions(self):
    for i,val in [(1,0),(3,True),(5,True)]:
      s=scenario()
      s[9][i]=val
      self.assertFalse(analyze([{"slow":s}])["events"])
    s=scenario()
    self.assertFalse(analyze([{"slow":s[:6]+s[10:]}])["events"])
    self.assertFalse(analyze([{"gps":{}}])["events"])

  def test_moving(self):
    s=scenario()
    for x in s:
      x[11]=2
    self.assertFalse(analyze([{"slow":s}])["events"][0]["closing"])

  def test_capture(self):
    m=Mock()
    m.sub_sock.side_effect=lambda k,conflate:k
    car=Obj(vEgoRaw=.5,vEgo=0,standstill=False,gasPressed=False,brakePressed=False,
            cruiseState=Obj(standstill=False,enabled=True),aEgo=-.1)
    data={"carState":car,"carParams":Obj(openpilotLongitudinalControl=False),
          "radarState":Obj(leadOne=Obj(status=True,dRel=6,vLead=0)),
          "carControl":Obj(enabled=True,actuators=Obj(accel=-.8,longControlState="stopping"),actuatorsOutput=Obj(accel=-.7)),
          "longitudinalPlan":Obj(hasLead=True,speeds=[1,0])}
    m.recv_one_or_none.side_effect=lambda k:Obj(valid=True,logMonoTime=1000000000,**data)
    a=StopCapture(m,lambda:1.01)
    self.assertEqual(a.sample(.1)[9:],[True,6,0,True,0,"stopping",-.8,-.7,-.1,False,True])
    self.assertIsNone(a.sample(.11))
    self.assertIsNone(StopCapture(m,lambda:2).sample(.1))

  def test_oscillation(self):
    seq=[[i*50,3,0,0,math.sin(i*math.pi/10),math.sin((i+4)*math.pi/10),20,i*50] for i in range(200)]
    self.assertEqual(wheel([{"tracking":seq}])["events"][0]["lag"],200)
    seq[50]=None
    self.assertEqual(wheel([{"tracking":seq}])["checked"],0)

  def test_offline_filter(self):
    x=np.arange(100)/100
    v=np.full(100,25.)
    self.assertTrue(np.allclose(curve(v,x,0*x,False),x))
    self.assertLess(curve(v,x,0*x,True)[-1],x[-1])
