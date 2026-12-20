import os
import unittest
from pathlib import Path
from lead_lab import Obj, models, sequence
from parked_check import describe


class Probe(unittest.TestCase):
  def test_route(self):
    for value,text in [(True,"개별 레이더 물체"),(False,"순정 크루즈의 앞차 정보"),(None,"미확인")]:
      report=describe({"schema":1,"settings":{} if value is None else {"UseRadarTrack":value}})
      self.assertIn("개인판 기준 입력 설정 · "+text, report)


@unittest.skipUnless(os.getenv("LEAD_SOURCES"),"pinned upstream sources required")
class Leads(unittest.TestCase):
  def setUp(self):
    self.mods=models(Path(os.environ["LEAD_SOURCES"]))

  def counts(self,*args):
    rows=list(sequence(self.mods,*args))[1:]
    return [sum(row[i]!="없음" for row in rows) for i in (2,3,4)]

  def test_decay(self):
    for q,expected in [(0,[0,2,0]),(.35,[0,5,0]),(.38,[0,6,10]),(.40,[0,7,15]),(.5,[0,15,15]),(.51,[15,15,15])]:
      self.assertEqual(self.counts(q,False),expected)

  def test_edges(self):
    for side,d,v,expected in [(0,5,.6,15),(1.49,5,.6,15),(1.5,5,.6,0),(0,25,.6,0),(0,5,4,0)]:
      self.assertEqual(self.counts(0,True,side,d,v)[0],expected)

  def test_secondary(self):
    t=Obj(potential_low_speed_lead=lambda v:True,dRel=5,get_RadarState=lambda:dict(status=True,radar=True))
    for flag in (True,False):
      state=self.mods[0].get_lead(.6,True,[t],Obj(prob=.5),low_speed_override=flag)
      self.assertEqual(state["status"],flag)

  def test_raw(self):
    p=self.mods[0]
    p._update.__globals__.update(USE_RADAR_TRACK=True,RADAR_START_ADDR=0x500,RADAR_MSG_COUNT=1)
    radio=Obj(rcp=Obj(can_valid=True,vl={}),pts={},track_id=0)
    for state in (3,4,2,3):
      radio.rcp.vl["RADAR_TRACK_500"]=dict(STATE=state,AZIMUTH=0,LONG_DIST=5.,REL_SPEED=-.6,REL_ACCEL=0)
      self.assertEqual(len(p._update(radio,set()).points),int(state in (3,4)))
