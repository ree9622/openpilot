"""Offline-only ablation of two features from the pinned personal source."""
import ast
from collections import deque
import csv
import math
from numbers import Number
from pathlib import Path
import random
import subprocess
import sys
from types import SimpleNamespace as Obj

REV="490b50f5243de60dad0399b59643b0b2cd75eb87"


def controllers():
  def interp(x,xs,ys):
    if x<=xs[0]: return ys[0]
    for j in range(1,len(xs)):
      if x<=xs[j]:
        return ys[j-1]+(ys[j]-ys[j-1])*(x-xs[j-1])/(xs[j]-xs[j-1])
    return ys[-1]
  class Base:
    def __init__(self,*_): self.steer_max=1.
    def _check_saturation(self,flag,_): return flag
  env=dict(Number=Number,math=math,deque=deque,LatControl=Base,
           Params=lambda:Obj(get=lambda *a,**kw:None,get_bool=lambda _:False),
           log=Obj(ControlsState=Obj(LateralTorqueState=Obj(new_message=Obj))),
           MIN_STEER_SPEED=1.,ACCELERATION_DUE_TO_GRAVITY=9.81,
           clip=lambda x,a,b:max(a,min(b,x)),interp=interp)
  for name in ("pid","latcontrol_torque"):
    path="selfdrive/controls/lib/"+name+".py"
    raw=subprocess.check_output(["git","-C",str(Path(__file__).resolve().parents[2]),"show",REV+":"+path])
    module=ast.parse(raw)
    module.body=[n for n in module.body if isinstance(n,(ast.Assign,ast.ClassDef,ast.FunctionDef))]
    exec(compile(module,path,"exec"),env)
  return env["LatControlTorque"]


def run(cls,case,learning,jerk,seconds=180,seed=20):
  # Fictional normalized plant. No vehicle-specific coefficients or interfaces.
  tune=Obj(kf=.6,kp=.18,ki=.06,friction=.055,useSteeringAngle=False,steeringAngleDeadzoneDeg=0)
  cp=Obj(lateralTuning=Obj(torque=tune))
  ctrl=cls(cp,Obj(get_steer_feedforward_function=lambda:None))
  ctrl.live_learning_enabled=learning
  if not jerk: ctrl.jerk_gain=0.
  v=12 if case=="저속" else 22
  cs=Obj(vEgo=v,steeringAngleDeg=0,steeringPressed=False,steeringRateLimited=False)
  vm=Obj(calc_curvature=lambda *a:0)
  params=Obj(angleOffsetDeg=0,roll=0)
  llk=Obj(angularVelocityCalibrated=Obj(value=[0,0,0]))
  delay=deque([0.]*(30 if case=="응답 지연" else 10))
  y=prev=se=variation=0.
  rng=random.Random(seed)
  for i in range(seconds*100):
    t=i/100
    freq=2.1 if case=="연속 전환" else .65
    ref=.53*math.sin(t*freq)+.16*math.sin(1.7*t)
    request=ref+(.035*rng.gauss(0,1) if case=="목표 잡음" else 0)
    llk.angularVelocityCalibrated.value[2]=y/v
    out,_,_=ctrl.update(True,cs,cp,vm,params,None,request/v**2,0,llk)
    u=-out
    delay.append(u)
    command=delay.popleft()
    friction=.095 if case=="마찰 변화" and t>=seconds/2 else .045
    y+=(math.copysign(max(0,abs(command)-friction),command)*1.6-y)*.07
    if i>=seconds*50:
      se+=(y-ref)**2
      variation+=abs(u-prev)
    prev=u
  return (round(math.sqrt(se/(seconds*50)),6),round(variation/(seconds/2),6),
          ctrl.learner.valid_count,*[round(x,6) for x in ctrl.learner.get_learned_params()])


def main(out):
  cls=controllers()
  with out.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["입력","학습","변화율 보상","추종 오차 제곱평균제곱근","초당 출력 총변동","학습 표본","마찰 추정","학습 배율"])
    for case in ("완만한 전환","연속 전환","마찰 변화","응답 지연","목표 잡음","저속"):
      for a,b in [(0,0),(1,0),(0,1),(1,1)]:
        w.writerow([case,a,b,*run(cls,case,a,b)])


if __name__=="__main__":
  main(Path(sys.argv[1]))
