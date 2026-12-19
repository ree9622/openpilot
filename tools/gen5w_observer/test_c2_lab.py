import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import patch,Mock

import car_setup
from curve_lab import scenarios
from delay_review import analyze,Capture
import field_run


def signal(ms):
  def wave(t):
    return .5*math.sin(2*t)+.3*math.sin(5*t)+.1*math.sin(9*t)
  return [[j*50,3,wave(j/20),wave(j/20-ms/1000)] for j in range(1510)]


class Lab(unittest.TestCase):
  def test_delay(self):
    for ms in [150,350,600,850]:
      samples=signal(ms)
      for i,p in enumerate(samples):
        p[3]+=.01*math.cos(i)
      self.assertEqual(analyze([dict(tracking=samples)])["ms"],ms)

  def test_hold(self):
    samples=signal(350)
    for seq in [[],samples[:700],signal(0),signal(1000),[None if i%400==0 else p for i,p in enumerate(samples)],
                [[i*50,3,0,0] for i in range(1600)],samples[:700]+signal(650)[700:]]:
      self.assertIsNone(analyze([dict(tracking=seq)])["ms"])

  def test_capture(self):
    car=Obj(vEgo=20,steeringPressed=False,leftBlinker=False,rightBlinker=False)
    state=Obj(active=True,saturated=False,desiredLateralAccel=1,actualLateralAccel=.7)
    ctrl=Obj(active=True,lateralControlState=Obj(which=lambda:"torqueState",torqueState=state))
    m=Mock()
    m.sub_sock.side_effect=lambda k,conflate:k
    m.recv_one_or_none.side_effect=lambda k:Obj(valid=True,logMonoTime=1000000000,carState=car,controlsState=ctrl)
    c=Capture(m,lambda:1.01)
    self.assertEqual(c.sample(),[0,3,1,.7])
    car.steeringPressed=True
    self.assertIsNone(c.sample())
    car.steeringPressed=False
    state.saturated=True
    self.assertIsNone(c.sample())

  def test_curves(self):
    runs=scenarios()
    self.assertEqual(len(runs),36)
    for r in runs:
      self.assertAlmostEqual((r["target"]/3.6)**2/r["radius"],1.6)
      self.assertEqual(r["state"]=="미도달",r["lateral"]>1.6)
      self.assertEqual(r["points"][-1][1],0)

  def test_registration(self):
    def run(args,**kwargs):
      if "shell" in args:
        if "dumpsys" in args[-1]:
          return Obj(stdout=b"versionCode=6 ")
        if "am start" in args[-1]:
          return Obj(stdout=b"Status: ok")
      return Obj(stdout=b"")
    with patch("field_run.subprocess.run",side_effect=run),patch("field_run.shutil.which",return_value="adb"):
      field_run.launch_nav("192.168.1.2","a"*32,b"fixture",900,True)

  def install(self,bad):
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp)
      for f in ("Observer.apk","device_snapshot.py"):
        (root/f).write_bytes(b"PK-new")
      (root/"checksums.json").write_text(json.dumps({f:car_setup.digest(b"PK-new") for f in ("Observer.apk","device_snapshot.py")}))
      seen=[]
      def adb(*args):
        if args[0]=="get-state":return b"device"
        if args[0]=="shell":return b"package:/data/app/io.c2nav.observer-1.apk"
        if args[0]=="pull":
          Path(args[-1]).write_bytes(b"PK-old" if "install" not in seen else b"PK-new")
        if args[0]=="install":
          seen.append("install")
          return b"Success"
      def call(cmd,**kwargs):
        if "data" in kwargs:
          seen.append(cmd.split()[-1])
          return b"failed" if bad else b"verified 7"
        return b"received" if "echo received" in cmd else b"parked"
      with patch.object(car_setup,"BASE",root),patch.object(car_setup.setup,"kit"),patch.object(car_setup.setup,"pair",side_effect=lambda *args:seen.append("pair")):
        args=(call,adb,"192.168.1.2","192.168.1.3",root/"run")
        if bad:
          with self.assertRaises(RuntimeError):car_setup.install(*args)
        else:
          car_setup.install(*args)
        return seen

  def test_installer(self):
    self.assertEqual(self.install(False),["backup","install","pair","verify"])

  def test_failed_backup(self):
    self.assertEqual(self.install(True),["backup"])
