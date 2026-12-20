"""Isolated selector tests with artificial observations, not an on-road controller."""
import ast
import csv
import hashlib
import json
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace as Obj

PINS={
 "personal":"1eea1edf75742ccba8ca0de94baa6d9f6f9c096eab7534478e74bb7bff3dcdfe",
 "helpers":"88ad719c2128c5076e16a95e04bd359495cae0079d2db1451b297e2953f619af",
 "hyundai":"c11039ed5505cd3f82cca67d544c0a2399737c200b6f0f6b4f33a49a2e1664ff",
 "primary":"e83731ef4f914cccd06eebc9c5018dfac9ffa537ef79675b07c762600b4e58a5",
 "filter":"5b242cb50a14b0f479eb75b144f38f699f9d6b19969cdc0e0b1a34e6f6532d1d",
 "commaai":"3eaf5bb5c29cd82ae6434b087994393568f794b145415823852cecd01187255c"}


def select(root,key,names):
  raw=(root/(key+".py")).read_bytes().replace(b"\r\n",b"\n")
  if hashlib.sha256(raw).hexdigest()!=PINS[key]:
    raise ValueError("source mismatch: "+key)
  tree=ast.parse(raw)
  # Only selected function definitions are loaded, with local test doubles for messages.
  return [n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]


def models(root):
  def build(nodes,**kw):
    env=dict(math=math,dataclass=dataclass,replace=replace,RADAR_TO_CAMERA=1.52,
             _LEAD_ACCEL_TAU=1.5,V_EGO_STATIONARY=4.,v_ego_stationary=4.,**kw)
    mod=ast.Module(body=ast.parse("from __future__ import annotations").body+nodes,type_ignores=[])
    exec(compile(mod,"selectors","exec"),env)
    return Obj(**env)
  helper=build(select(root,"helpers",["potential_low_speed_lead","get_RadarState_from_vision"]))
  cl=type("Cluster",(),{"get_RadarState_from_vision":helper.get_RadarState_from_vision})
  radar=Obj(RadarData=Obj(new_message=Obj,RadarPoint=Obj(new_message=Obj)))
  p=build(select(root,"personal",["get_lead","laplacian_cdf","match_vision_to_cluster"])+
          select(root,"hyundai",["_update"]),Cluster=cl,USE_RADAR_TRACK=False,car=radar)
  p.low=helper.potential_low_speed_lead
  o=build(select(root,"commaai",["get_lead","laplacian_pdf","match_vision_to_track",
           "get_RadarState_from_vision","potential_low_speed_lead"])+select(root,"filter",["FirstOrderFilter"]))
  c=build(select(root,"primary",["vision_lead_from_model","_finite","_first","_update_vision_fallback",
          "unconditional_scc_match"]),VisionLead=Obj,VisionRadarMatch=Obj,RADAR_TO_CAMERA_M=1.52,
          VISION_LEAD_MIN_PROB=.40,VISION_LEAD_HOLD_MIN_PROB=.35,VISION_LEAD_HOLD_MAX_FRAMES=10)
  return p,o,c


@dataclass
class Point:
  d_rel:float
  y_rel:float
  source:str="scc"
  measured:bool=True
  yv_rel:float=0.


def sequence(mods,prob,valid,side=0.,distance=5.4,speed=.6):
  p,o,c=mods
  radio=Obj(rcp=Obj(can_valid=True),pts={},track_id=0)
  filt=o.FirstOrderFilter(0.,.2,.05)
  hold=Obj(_vision_fallback=None,_vision_fallback_hold_frames=0)
  for i in range(16):
    q=.9 if i==0 else prob
    measured=valid or i==0
    radio.rcp.vl={"SCC11":dict(ACC_ObjStatus=int(measured),ACC_ObjDist=distance,
                              ACC_ObjLatPos=-side,ACC_ObjRelSpd=-speed)}
    pts=p._update(radio,set()).points
    lead=Obj(x=[distance+1.52],y=[0],v=[0],a=[0],xStd=[1],vStd=[1],yStd=[1],prob=q)
    def track(low):
      t=Obj(dRel=distance,yRel=side,vRel=-speed)
      t.potential_low_speed_lead=lambda v:low(t,v)
      t.get_RadarState=lambda *args:dict(status=True,present=True,radar=True,dRel=distance)
      return t
    old=p.get_lead(speed,True,[track(p.low)] if pts else [],lead)
    if q>filt.x:
      filt.x=q
    else:
      filt.update(q)
    new=o.get_lead(speed,True,{0:track(o.potential_low_speed_lead)} if measured else {},lead,speed,filt.x)
    # SCC-only mode. Identical measured points at selector input, no raw CAN timing simulation.
    c._update_vision_fallback(hold,c.vision_lead_from_model(Obj(leadsV3=[lead])))
    match=c.unconditional_scc_match([Point(distance,side)] if measured else [])
    def label(d):
      return "레이더" if d.get("radar") else "영상" if d.get("status") or d.get("present") else "없음"
    yield (i,round(filt.x,5),label(old),label(new),
           "레이더" if match else "영상" if hold._vision_fallback else "없음")


CASES=[("정상 유지",.9,True),("레이더 해제",.9,False),("영상만 약화",0,True),
       ("동시 약화",0,False),("영상 신뢰도 0.35",.35,False),("영상 신뢰도 0.38",.38,False),
       ("영상 신뢰도 0.40",.40,False),("영상 신뢰도 0.50",.5,False),
       ("가로 1미터",0,True,1.),("가로 1.49미터",0,True,1.49),("가로 1.5미터",0,True,1.5),
       ("거리 25미터",0,True,0.,25.),("속력 초속 4미터",0,True,0.,5.4,4.),
       ("거리 0.7미터",0,True,0.,.7)]


def run(root):
  mods=models(root)
  charts=[]
  with (root/"LEADS.csv").open("w",encoding="utf-8-sig",newline="") as a,(root/"FRAMES.csv").open("w",encoding="utf-8-sig",newline="") as b:
    w,z=csv.writer(a),csv.writer(b)
    w.writerow(["조건","개인판 유지 횟수","오픈파일럿 유지 횟수","당근 순정 신호 방식 유지 횟수"])
    z.writerow(["조건","관측 번호","오픈파일럿 보정 신뢰도","개인판","오픈파일럿","당근 순정 신호 방식"])
    for label,*args in CASES:
      trace=list(sequence(mods,*args))
      charts.append([label,args,trace])
      z.writerows([[label,*row] for row in trace])
      w.writerow([label,*[sum(r[j]!="없음" for r in trace[1:]) for j in (2,3,4)]])


  template=Path(__file__).with_name("lead_lab.html").read_text(encoding="utf8")
  (root/"REVIEW.html").write_text(template.replace("__DATA__",json.dumps(charts,ensure_ascii=False)),encoding="utf8")


if __name__=="__main__":
  run(Path(sys.argv[1]))
