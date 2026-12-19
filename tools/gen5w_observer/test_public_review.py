import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch

from direct_setup import completed_data
from trip_health import collect
from trip_events import transitions
from direction_review import decide
from public_torque import replay
import numpy as np


class Review(unittest.TestCase):
  def test_capture(self):
    obj = Obj(steerRatio=15,cumLagMs=0,enabled=False,alertType="other/private")
    self.assertNotIn("hint",collect("controlsState",obj))
    obj.alertType="buttonCancel/userDisable"
    self.assertEqual(collect("controlsState",obj)["hint"],"buttonCancel")
    car=Obj(steeringAngleDeg=0,steeringPressed=False,vEgo=10,cruiseState=Obj(enabled=True,speed=20))
    self.assertEqual(collect("carState",car)["set_kph"],72)
    car.cruiseState.enabled=False
    self.assertNotIn("set_kph",collect("carState",car))

  def test_gap(self):
    a=dict(gps={},elapsed_ms=0,health=dict(assist_enabled=True,set_kph=80))
    b=dict(gps={},elapsed_ms=1000,health=dict(assist_enabled=False,set_kph=60,hint="private",read_failures=1))
    self.assertFalse(transitions([a,b])["items"])
    b["elapsed_ms"]=500
    events=transitions([a,b])
    self.assertEqual(len(events["items"]),2)
    self.assertNotIn("private",str(events))
    self.assertEqual(events["failures"],1)
    self.assertEqual(transitions([dict(gps={},elapsed_ms=0),b])["assist_pairs"],0)

  @patch("time.sleep")
  def test_retry(self,sleep):
    good=b'{"summary":{}}'
    with patch("builtins.input",side_effect=[PermissionError(),b'{"summ',good]) as read:
      self.assertEqual(completed_data(read),good)
    self.assertIsNone(completed_data(lambda:b'{"summary":false}'))
    self.assertEqual(sleep.call_count,4)

  def test_direction(self):
    a,b=[("서쪽마을",300)],[("동쪽마을",200)]
    self.assertEqual(decide("동쪽마을→서쪽마을",a,b,1)[0],"연결 지명 일치")
    self.assertEqual(decide("동쪽마을←서쪽마을",a,b,1)[0],"반대 방향 단서")
    self.assertIn("보류",decide("양방향",a,b,1)[0])
    self.assertEqual(decide("서쪽마을 방면",a,a,1)[0],"단서 상충")

  def test_legacy(self):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from drive_report import write_report
    with TemporaryDirectory() as folder:
      path=Path(folder)/"legacy.jsonl"
      path.write_text('{"gps":{"status":"no_fix"},"elapsed_ms":0}\n{"summary":{}}\n')
      self.assertEqual(write_report(path)["transitions"]["items"],[])

  def test_timebase(self):
    self.assertEqual(replay(None,np.zeros((599,7))),("형식 제외",))
