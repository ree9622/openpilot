"""Offline 10 Hz review of high-speed torque samples, compatible with legacy rows."""
import math


def analyze(rows):
  batch=[]
  events=[]
  checked=0
  for row in rows:
    for p in row.get("tracking",[]):
      if not p or len(p)<8 or p[1]!=3 or not all(type(x) in (int,float) and math.isfinite(x) for x in p):
        batch=[]
        continue
      if batch and not 10<=p[0]-batch[-1][0]<=120:
        batch=[]
      batch.append(p)
      if p[0]-batch[0][0]<9900:
        continue
      try:
        import numpy as np
      except ImportError:
        return dict(checked=0,events=[],unavailable=True)
      from public_steering import shake
      from command_compare import compare
      a=np.array(batch)
      batch=[]
      target,wheel,cmd,v=[np.interp(a[0,0]+np.arange(100)*100,a[:,0],a[:,k]) for k in (2,4,5,6)]
      if min(v)<15:
        continue
      result=shake(wheel,target,v)
      if result is None:
        continue
      checked+=1
      if result[-1]=="검토":
        lag,corr=compare(cmd,wheel)
        events.append(dict(t=a[0,7]/1000,rms=float(result[0]),switches=int(result[3]),lag=lag,corr=corr))
  return dict(checked=checked,events=events)
