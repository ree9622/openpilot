import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import patch

import field_gps
import trip_health as health
from trip_demo import generate


class TripHealthTests(unittest.TestCase):
  def test_settings(self):
    with tempfile.TemporaryDirectory() as folder:
      root=Path(folder)
      for key,val in zip(health.SETTINGS,("3","-8","36","1550","1750","1")):
        (root/key).write_text(val)
      params=health.settings(root)
      self.assertEqual(params,dict(method_setting=3,angle_adjust_deg=-.8, actuator_s=.36, base_ratio=15.5,
                                  max_ratio=17.5, live_ratio_enabled=1))
      (root/"SteerRatioAdj").write_text("bad")
      self.assertNotIn("base_ratio",health.settings(root))

  def test_units(self):
    self.assertEqual(health.collect("modelV2",Obj(modelExecutionTime=.025,frameDropPerc=1)),
                     dict(inference_ms=25,drop_percent=1))
    car=health.collect("carState",Obj(steeringAngleDeg=3.5,vEgo=10,steeringPressed=True))
    self.assertEqual(car["speed_kph"],36)
    cal=health.collect("liveCalibration",Obj(calStatus=2,calPerc=10,rpyCalib=[0,math.pi/180,-math.pi/90]))
    self.assertEqual((cal["pitch_deg"],cal["yaw_deg"]),(1,-2))
    temp=health.collect("deviceState",Obj(cpuTempC=[0,51,54,float("nan")],gpuTempC=[],freeSpacePercent=1,thermalStatus="red"))
    self.assertEqual(temp["cpu_c"],54)
    self.assertNotIn("gpu_c",temp)
    data=health.summary([dict(health=dict(**temp,**cal,offset_deg=-10,learned_valid=False,inference_ms=51),
                             steering=dict(base_ratio=16,max_ratio=14))])
    self.assertEqual(set(data["flags"]),{"low_storage","thermal_warning","cal_invalid","offset_range",
                                        "learned_invalid","over_frame","ratio_range"})
    self.assertIsNone(data["metrics"]["wheel_deg"])

  def test_message_age(self):
    class Messaging:
      def sub_sock(self,name,conflate):
        return name
      def recv_one_or_none(self,name):
        if name=="carState":
          return Obj(logMonoTime=1000000000,valid=True,carState=Obj(steeringAngleDeg=22,vEgo=10,steeringPressed=True))
        if name=="modelV2":
          return Obj(logMonoTime=3000000000,valid=True,modelV2=Obj(modelExecutionTime=.033,frameDropPerc=.1))
        return None
    monitor=health.Monitor(Messaging(),lambda:3.2)
    self.assertEqual(monitor.read(),dict(inference_ms=33,drop_percent=.1))

  def test_path_gaps(self):
    fixes=iter([(37.123456,127.234567,0,2),"no_fix",(37.124456,127.234567,0,2)])
    def read():
      return next(fixes)
    read.monitor=Obj(read=lambda:dict(wheel_deg=5))
    rows=[]
    with patch("trip_health.settings",return_value={"base_ratio":15.5}):
      field_gps.record(Obj(lookup=lambda v:{"status":"no_candidate"}),read,rows.append,3,stopped=lambda:len(rows)>=3)
    self.assertEqual(rows[0]["xy"],[0,0])
    self.assertNotIn("xy",rows[1])
    self.assertEqual(rows[2]["xy"],[0,111])
    self.assertNotIn("37.123456",json.dumps(rows))
    self.assertNotIn("127.234567",json.dumps(rows))
    self.assertEqual(rows[0]["steering"]["base_ratio"],15.5)
    self.assertEqual(rows[2]["health"]["wheel_deg"],5)

  def test_preview(self):
    with tempfile.TemporaryDirectory() as tmp:
      report=generate(Path(tmp))
      self.assertEqual((report["false_positives"],report["false_negatives"]),(1,1))
      html=(Path(tmp)/"example.report.html").read_text(encoding="utf8")
      self.assertNotIn("__DATA__",html)
      self.assertNotIn("https://",html)
      self.assertIn("가상 주행",html)
      self.assertIn("over_frame",report["health"]["flags"])
