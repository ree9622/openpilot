"""Offline 10 Hz screening. Neither steering faults nor actuator calibration."""
import csv
import hashlib
import sys
import zipfile
from pathlib import Path
import numpy as np



def shake(angle,desired,speed):
  # Straight targets only. Remove slow trends before looking for repeated cycles.
  if np.max(np.abs(desired)/speed**2)>.0005:
    return None
  residual=angle[10:-10]-np.convolve(angle,np.ones(21)/21,"valid")
  energy=abs(np.fft.rfft(residual*np.hanning(len(residual))))**2
  freq=np.fft.rfftfreq(len(residual),.1)
  band=(freq>=.5)&(freq<=2)
  peak=np.argmax(energy*band)
  power=energy[band].sum()/max(energy[1:].sum(),1e-12)
  rms=np.sqrt(np.mean(residual**2))
  signs=np.sign(residual[abs(residual)>=.3])
  switches=np.count_nonzero(np.diff(signs))
  flag=rms>=.35 and power>=.55 and switches>=8
  return [round(rms,4),round(freq[peak],3),round(power,3),switches,"검토" if flag else "기준 미만"]


def lag(x,y):
  # Equal support for negative and positive lags. Reject flat/ambiguous peaks.
  if min(np.ptp(x),np.ptp(y))<.5:
    return None
  a=x[10:-10]
  a=a-a.mean()
  b=np.lib.stride_tricks.sliding_window_view(y,len(a))
  b=b-b.mean(axis=1,keepdims=True)
  scores=(b@a)/np.maximum(np.linalg.norm(b,axis=1)*np.linalg.norm(a),1e-12)
  k=int(scores.argmax())
  if k in (0,20) or scores[k]<.9 or scores[k]-np.max(scores[abs(np.arange(21)-k)>=3])<.01:
    return None
  return (k-10)*100,round(float(scores[k]),4)


def windows(data,n):
  for i in range(0,len(data)-n+1,n):
    part=data[i:i+n]
    if np.isfinite(part).all() and np.all(part[:,1]>=15) and np.all(part[:,6]==1) and np.allclose(np.diff(part[:,0]),.1,atol=.001):
      yield part.T


def analyze(data):
  for t,v,angle,target,actual,local,_ in windows(data,100):
    result=shake(angle,target,v)
    yield "shake",[round(t[0],1),round(v.mean()*3.6,1),*(result or ["","","","","곡선 제외"])]
  for t,v,angle,target,actual,local,_ in windows(data,200):
    first,second=lag(target,actual),lag(target,local)
    valid=first and second and abs(first[0]-second[0])<=100
    yield "lag",[round(t[0],1),round(v.mean()*3.6,1),*(first or ["",""]),*(second or ["",""]),"일치" if valid else "보류"]


def main(src,out):
  from public_torque import SHA
  if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA:
    raise ValueError("source mismatch")
  columns=("t","vEgo","steeringAngleDeg","latAccelDesired","latAccelSteeringAngle","latAccelLocalizer")
  events={"shake":[],"lag":[]}
  with zipfile.ZipFile(src) as z:
    for name in z.namelist():
      rows=csv.DictReader(z.read(name).decode().splitlines())
      data=np.array([[*(float(r[k]) for k in columns),r["latActive"]=="True" and r["steeringPressed"]=="False"] for r in rows])
      for key,row in analyze(data):
        events[key].append([Path(name).stem,*row])
  header=["구간","시작 초","평균 시속"]
  for key,cols in [("shake",["잔차 실효각","주파수","대역 비율","방향 전환","판정"]),
                   ("lag",["각도 기반 시차","상관","위치 추정 기반 시차","교차 상관","판정"])]:
    with (out/(key.upper()+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
      w=csv.writer(f)
      w.writerow(header+cols)
      w.writerows(events[key])
  s=[r for r in events["shake"] if r[-1]!="곡선 제외"]
  delays=[r[3] for r in events["lag"] if r[-1]=="일치"]
  print("straight",len(s),"review",sum(r[-1]=="검토" for r in s),"eligible",len(events["shake"]))
  print("delay",len(delays),len(events["lag"]),np.quantile(delays,[.1,.5,.9]) if delays else None)


if __name__=="__main__":
  main(*map(Path,sys.argv[1:]))
