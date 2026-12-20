"""Offline sensitivity analysis only. Original obstacle builder, approximate solver."""
import ast
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace as Obj
import numpy as np
from scipy.optimize import minimize

REV="490b50f5243de60dad0399b59643b0b2cd75eb87"
T=10*(np.arange(13)/12)**2
DT=np.diff(T)
CASES=[("정지 앞차",0,None),("두 추적 소실",None,None),("두 번째 추적 유지",None,0),
       ("앞차 속력 0.5",.5,None),("앞차 속력 1",1,None),("앞차 속력 2",2,None)]


def builder():
  path="selfdrive/controls/lib/longitudinal_mpc_lib/long_mpc.py"
  raw=subprocess.check_output(["git","show",REV+":"+path])
  if hashlib.sha256(raw).hexdigest()!="9585857542321aac5cc3ade9d7ca998987f5ab235bae8fa6a6d15a8f2cc0a135":
    raise ValueError("source mismatch")
  mod=ast.parse(raw)
  cls=next(n for n in mod.body if isinstance(n,ast.ClassDef) and n.name=="LongitudinalMpc")
  cls.body=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in ("extrapolate_lead","process_lead","update")]
  update=next(n for n in cls.body if n.name=="update")
  update.body=update.body[:next(i for i,n in enumerate(update.body) if isinstance(n,ast.Expr) and
    isinstance(n.value,ast.Call) and getattr(n.value.func,"attr",None)=="run")]
  mod.body=[n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name in ("get_stopped_equivalence_factor","get_safe_obstacle_distance")]+[cls]
  env=dict(np=np,T_IDXS=T,T_DIFFS=np.diff(T,prepend=0),N=12,T_FOLLOW=1.45,MIN_ACCEL=-4.,
           SOURCES=["lead0","lead1","cruise","stop"],_LEAD_ACCEL_TAU=1.5,clip=np.clip,interp=np.interp,
           STOP_DISTANCE=6.,COMFORT_BRAKE=2.5,COST_E_DIM=5)
  exec(compile(mod,path,"exec"),env)
  return env["LongitudinalMpc"]


def make(cls,first,second,gap,headway):
  m=cls()
  m.x0=np.array([0.,.6,0.])
  m.stop_line=m.on_stopping=m.custom_tr_enabled=m.e2e=False
  m.lo_timer=0
  m.yref=np.zeros((13,6))
  m.params=np.zeros((13,5))
  m.prev_a=np.zeros(13)
  m.cruise_min_a,m.cruise_max_a=-1.2,1.488
  m.set_desired_TR=lambda _:setattr(m,"desired_TR",headway)
  def lead(v):
    return Obj(status=v is not None,dRel=gap,vLead=v,aLeadK=0.,aLeadTau=1.5)
  m.update(Obj(vEgo=.6),Obj(leadOne=lead(first),leadTwo=lead(second)),Obj(stopLine=Obj(prob=0.)),
           30/3.6,*np.zeros((3,13)))
  return m


def estimate(m):
  # Integrate piecewise constant jerk exactly. SLSQP uses hard kinematic bounds.
  def states(a):
    acc=np.r_[0.,a]
    j=np.diff(acc)/DT
    v=np.r_[.6,.6+np.cumsum((acc[:-1]+acc[1:])*DT/2)]
    x=np.r_[0.,np.cumsum(v[:-1]*DT+acc[:-1]*DT**2/2+j*DT**3/6)]
    return x,v,acc,j
  def cost(a):
    x,v,acc,j=states(a)
    desired=v*v/5+m.desired_TR*v+6
    e=(m.params[:,2]-x-desired)/(v+10)
    danger=np.minimum(0,(m.params[:,2]-x-.75*desired)/(v+10))
    weights=100*np.interp(T,[0,1,2],[1,1,0])
    return np.sum(DT*(3*e[:-1]**2+5*j*j+weights[:-1]*acc[:-1]**2+100*danger[:-1]**2))+3*e[-1]**2
  r=minimize(cost,np.zeros(12),method="SLSQP",bounds=[tuple(row[:2]) for row in m.params[1:]],
             constraints={"type":"ineq","fun":lambda a:states(a)[1][1:]},options={"maxiter":300,"ftol":1e-9})
  if not r.success:
    raise RuntimeError(r.message)
  return float(states(r.x)[1][6])


def run(folder):
  cls=builder()
  with (folder/"TARGET.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["가정","간격","시간 간격","끝 지점 기준","2.5초 장애물 환산 위치","2.5초 속력 추정","출발 속도 조건"])
    for gap in (3.5,5.4,7.5):
      for tr in (1.45,1.,2.):
        for label,a,b in CASES:
          m=make(cls,a,b,gap,tr)
          v=estimate(m)
          w.writerow([label,gap,tr,m.source,round(m.params[6,2],4),round(v,4),int(v>.8)])


if __name__=="__main__":
  run(Path(sys.argv[1]))
