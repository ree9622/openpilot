"""Offline comparison on preselected public windows. No feedback simulation."""
import csv
import hashlib
import math
import sys
import zipfile
from pathlib import Path
import numpy as np



def residual(x):
  return x[10:-10]-np.convolve(x,np.ones(21)/21,"valid")


def compare(command,wheel):
  x,y=residual(command),residual(wheel)
  if min(x.std(),y.std())<1e-6:
    return None,None
  corr=[np.corrcoef(x[5:-5],y[5+i:len(y)-5+i])[0,1] for i in range(-5,6)]
  peak=int(np.argmax(corr))
  confident=0<peak<10 and corr[peak]>=.65 and all(corr[peak]-r>.05 for j,r in enumerate(corr) if abs(j-peak)>=2)
  return (peak-5)*100 if confident else None,round(corr[peak],3)


def curve(v,target,roll,carrot):
  # 10 Hz target held across ten 100 Hz cycles. Both snapshots use a jerk cap of 5.
  prev=target[0]/v[0]**2
  out=[]
  for speed,a,r in zip(v,target,roll):
    if speed<15:
      raise ValueError("high speed comparison only")
    vv=speed**2
    cap=np.interp(speed,[80/3.6,120/3.6],[4.5,3]) if carrot else 3
    alpha=1-math.exp(-.01/.10) if carrot else 1
    for _ in range(10):
      diff=alpha*(a/vv-prev)
      prev+=max(-.05/vv,min(.05/vv,diff))
      prev=max(-.2,min(.2,max((9.81*r-cap)/vv,min((9.81*r+cap)/vv,prev))))
    out.append(prev*vv)
  return np.array(out)


def main(src,prior,out):
  from public_torque import SHA
  if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA:
    raise ValueError("source mismatch")
  with prior.open(encoding="utf-8-sig") as f:
    cases=[row for row in csv.DictReader(f) if row["판정"]=="검토"]
  with zipfile.ZipFile(src) as z, out.open("w",encoding="utf-8-sig",newline="") as f:
    names={Path(n).stem:n for n in z.namelist()}
    w=csv.writer(f)
    w.writerow(["구간","초","명령 선행 밀리초","명령 상관","필터 명령 선행 밀리초","필터 상관","핸들 실효각","원본 변화량","오픈파일럿 변화량","당근 변화량","오픈파일럿 목표 편차","당근 목표 편차"])
    for case in cases:
      name=case["구간"]
      start=round(float(case["시작 초"])*10)
      rows=list(csv.DictReader(z.read(names[name]).decode().splitlines()))[start:start+100]
      v,roll,target,angle,u,s=[np.array([float(r[k]) for r in rows]) for k in ("vEgo","roll","latAccelDesired","steeringAngleDeg","steer","steerFiltered")]
      a,b=[curve(v,target,roll,c) for c in (False,True)]
      w.writerow([name,start/10,*compare(u,angle),*compare(s,angle),case["잔차 실효각"],
                  *[round(abs(np.diff(x)).sum(),5) for x in (target,a,b)],
                  *[round(abs(target-x).mean(),6) for x in (a,b)]])


if __name__=="__main__":
  main(*map(Path,sys.argv[1:]))
