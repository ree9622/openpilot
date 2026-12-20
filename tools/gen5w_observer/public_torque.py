"""Open-loop replay only. Never connect this analysis to a vehicle."""
import csv
import hashlib
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace as Obj
import numpy as np
from torque_replay import controllers

SHA="bda075ad7ff25cbf989992eb075855c79039f3fabc63a8512825cbb5d87ed7b3"


def create(cls):
  tune=Obj(kf=1/2.7,kp=1/2.7,ki=.1/2.7,friction=.065,useSteeringAngle=False,steeringAngleDeadzoneDeg=0)
  cp=Obj(lateralTuning=Obj(torque=tune))
  ctrl=cls(cp,Obj(get_steer_feedforward_function=lambda:None))
  ctrl.jerk_gain=0.
  ctrl.live_learning_enabled=False
  return ctrl,cp


def read(f):
  reader=csv.DictReader(line.decode("utf8") for line in f)
  return np.array([(float(r["t"]),float(r["vEgo"]),float(r["steerFiltered"]),float(r["roll"]),
                    float(r["latAccelSteeringAngle"]),float(r["latAccelDesired"]),
                    r["latActive"]=="True" and r["steeringPressed"]=="False") for r in reader])


def replay(cls,data,observe=None):
  if not 400<=len(data)<=601 or data.shape[1]!=7 or not np.isfinite(data).all() or not np.allclose(data[:,0],np.arange(len(data))/10,atol=.001):
    return ("형식 제외",)
  base,cp=create(cls)
  trained,_=create(cls)
  learn=trained.learner
  # Upsample each half independently. Do not interpolate across invalid spans or the split.
  def half(a):
    x=np.arange((len(a)-1)*10+1)/10
    values=np.stack([np.interp(x,np.arange(len(a)),col) for col in a[:,1:].T],axis=1)
    return values.tolist()
  for v,u,roll,actual,target,ok in half(data[:300]):
    learn.add_point(ok==1,False,v,-u,actual)
  friction,factor=learn.get_learned_params()
  trained.live_learning_enabled=True
  learn.add_point=lambda *args:None
  if learn.valid_count<200:
    return ("학습 부족",)
  vm=Obj(calc_curvature=lambda *a:0)
  llk=Obj(angularVelocityCalibrated=Obj(value=[0,0,0]))
  params=Obj(angleOffsetDeg=0,roll=0)
  cs=Obj(steeringAngleDeg=0,steeringPressed=False,steeringRateLimited=False)
  results=[]
  for i,(v,u,roll,actual,target,ok) in enumerate(half(data[300:])):
    if ok!=1 or v<15:
      base.pid.reset()
      trained.pid.reset()
      continue
    cs.vEgo=v
    params.roll=roll
    llk.angularVelocityCalibrated.value[2]=actual/v
    outputs=[ctrl.update(True,cs,cp,vm,params,None,target/v**2,0,llk)[0] for ctrl in (base,trained)]
    if i%10==0:
      results.append((i,u,*outputs))
  if len(results)<100:
    return ("평가 부족",)
  a=np.asarray(results)
  if observe is not None:
    observe(data[300:][a[:,0].astype(int)//10],np.abs(a[:,2:]-a[:,1:2]))
  error=np.mean(np.abs(a[:,2:]-a[:,1:2]),axis=0)
  variation=np.abs(np.diff(a[:,2:],axis=0))[np.diff(a[:,0])==10].sum(axis=0)
  return ("평가",len(a),*error,*variation,friction,factor)


def main(src,out):
  if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA:
    raise ValueError("source mismatch")
  cls=controllers()
  with zipfile.ZipFile(src) as z,out.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["구간","판정","평가 표본","기본 명령 차이","학습 명령 차이","기본 변동","학습 변동","학습 마찰","학습 배율"])
    for k in z.namelist():
      with z.open(k) as stream:
        w.writerow([Path(k).stem,*replay(cls,read(stream))])


if __name__=="__main__":
  main(Path(sys.argv[1]),Path(sys.argv[2]))
