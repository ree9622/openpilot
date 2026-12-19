"""Synthetic, flat-road kinematics only. No connection to vehicle or sensors."""
import json
import math
import sys
from pathlib import Path


def simulate(start, target, available, lag=1., peak=1.5, margin=30):
  if not all(math.isfinite(x) for x in (start,target,available,lag,peak,margin)) or not (
      0<target<start<=160 and 0<available<=2000 and 0<=lag<=10 and 0<peak<=5 and margin>=0):
    raise ValueError("invalid scenario")
  v = start/3.6
  delta = (start-target)/3.6
  duration = 1.5*delta/peak
  ramp = duration*(v-delta/2)
  required = v*lag+ramp+margin
  coast = max(0.,available-required)/v+lag
  def motion(t):
    u = min(1.,max(0.,(t-coast)/duration))
    speed = v-delta*u*u*(3-2*u)
    x = v*min(t,coast)+duration*(v*u-delta*(u**3-.5*u**4))+max(0.,t-coast-duration)*(v-delta)
    accel = -6*delta*u*(1-u)/duration
    return x,speed*3.6,accel
  low,high = 0.,available*3.6/target
  for _ in range(60):
    mid=(low+high)/2
    if motion(mid)[0]<available:
      low=mid
    else:
      high=mid
  pts = []
  for i in range(201):
    t=high*i/200
    x,kph,a=motion(t)
    pts.append([round(t,3),round(available-x,3),round(kph,3),round(a,4)])
  return dict(start=start,target=target,available=available,lag=lag,peak=peak,
              required=round(required,2),begin=round(max(0.,available-v*coast),2),
              reached=round(available-v*coast-ramp,2),at=pts[-1][2],points=pts,
              state="미도달" if available<v*coast+ramp-1e-7 else
                    "여유 부족" if available<required-1e-7 else "여유 확보")


def examples():
  return [simulate(a,b,d,l,p) for a,b in [(80,60),(90,60),(100,60),(80,50)]
          for d in (400,200,100) for l in (1,2) for p in (1.5,2)]


def generate(folder):
  data=examples()
  template=Path(__file__).with_name("camera_sim.html").read_text(encoding="utf-8-sig")
  (folder/"CAMERA.html").write_text(template.replace("__RUNS__",json.dumps(data)),encoding="utf8")
  return data


if __name__=="__main__":
  from collections import Counter
  print(Counter(s["state"] for s in generate(Path(sys.argv[1]))))
