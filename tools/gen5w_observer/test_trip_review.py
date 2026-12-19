from types import SimpleNamespace as Obj
import unittest

from trip_health import collect
from trip_review import lane_measurement, navigation, steering


class ReviewTest(unittest.TestCase):
  def test_geometry(self):
    def line(y):
      return Obj(x=[0,12,24],y=[y]*3)
    m=Obj(laneLines=[None,line(-2.2),line(1.4)],laneLineProbs=[0,.91,.95])
    self.assertEqual(lane_measurement(m),dict(lane_cm=40))
    m.laneLines[1].y[-1]+=.8
    m.laneLines[2].y[-1]+=.8
    self.assertEqual(lane_measurement(m),{})
    m.laneLines=[None,line(-1.8),line(1.8)]
    m.laneLineProbs[2]=.65
    self.assertEqual(lane_measurement(m),{})

  def test_controls(self):
    state=Obj(which=lambda:"pidState",pidState=Obj(active=False))
    s=Obj(lateralControlState=state,active=True,steerRatio=15,cumLagMs=0)
    self.assertFalse(collect("controlsState",s)["active"])
    state.pidState.active=True
    self.assertTrue(collect("controlsState",s)["active"])

  def test_exclusions(self):
    h=dict(wheel_deg=1,lane_cm=-40,driver_steering=False,blinker=False,learned_valid=True,
           cal_status=1,active=True,speed_kph=65)
    rows=[dict(elapsed_ms=i*500,gps={},health=h.copy()) for i in range(20)]
    self.assertEqual(steering(rows)["alerts"][0]["kind"],"left")
    for key,value in dict(active=False,driver_steering=True,blinker=True,learned_valid=False,
                          speed_kph=15,cal_status=0).items():
      rows[8]["health"]=dict(h,**{key:value})
      self.assertEqual(steering(rows)["checked"],0)
    rows[8]["health"]=h.copy()
    self.assertEqual(steering(rows[:7]+rows[8:])["checked"],0)
    for r in rows:
      r["health"]["lane_cm"]=0
    self.assertFalse(steering(rows)["alerts"])
    for i,r in enumerate(rows):
      r["health"]["wheel_deg"]=3 if i%4<2 else -3
    self.assertEqual(steering(rows)["alerts"][0]["kind"],"swing")

  def test_navigation(self):
    cam=dict(status="unknown_level",candidate_types=["speed"],nearby_layers=["ground"],alignment="along")
    rows=[dict(elapsed_ms=i*500,xy=[max(0,i-10)*6,min(i,10)*6],
               gps=cam if i==10 else {}) for i in range(21)]
    def reason():
      return navigation(rows)["events"][0]["kind"]
    self.assertEqual(reason(),"no_guidance")
    rows[8]["turn"]=dict(maneuver="right",raw_distance=99999)
    self.assertEqual(reason(),"turn_match")
    rows[8]["turn"]["maneuver"]="left"
    self.assertEqual(reason(),"turn_conflict")
    rows[9]["turn"]=dict(maneuver="reset")
    self.assertEqual(reason(),"no_guidance")
    del rows[9]["turn"]
    del rows[14]["xy"]
    self.assertEqual(reason(),"path_hold")
    cam["nearby_layers"].append("bridge")
    self.assertEqual(reason(),"road_hold")

  def test_legacy(self):
    self.assertEqual(steering([dict(gps={},elapsed_ms=0)])["checked"],0)
    self.assertFalse(navigation([])["events"])


  def test_late_guidance(self):
    cam=dict(status="consistent",candidate_types=["speed"],nearby_layers=["ground"],alignment="along")
    rows=[dict(elapsed_ms=i*500,xy=[0,i*6],gps=cam if i in (10,12) else {}) for i in range(24)]
    rows[11]["turn"]=dict(maneuver="right")
    self.assertEqual(navigation(rows)["counts"],{"straight":1})
    rows[11]["turn"]=dict(maneuver="reset")
    self.assertEqual(navigation(rows)["counts"],{"no_guidance":1})
