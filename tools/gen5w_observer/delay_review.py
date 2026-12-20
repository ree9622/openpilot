"""Read-only tracking delay. No controller parameters are written."""
import math
from bisect import bisect_left
from statistics import median


class Capture:
  def __init__(self, messaging, clock):
    self.m, self.clock = messaging, clock
    self.socks = [messaging.sub_sock(k,conflate=True) for k in ("carState","controlsState")]
    self.first = None

  def sample(self):
    try:
      car, ctrl = [self.m.recv_one_or_none(s) for s in self.socks]
      now = self.clock()
      if not all(e is not None and e.valid and 0<=now-e.logMonoTime/1e9<=.12 for e in (car,ctrl)):
        return
      if abs(car.logMonoTime-ctrl.logMonoTime)>60000000:
        return
      c, s = car.carState, ctrl.controlsState
      if not (15<=c.vEgo<=60 and s.active) or c.steeringPressed or c.leftBlinker or c.rightBlinker:
        return
      union = s.lateralControlState
      name = union.which()
      state = getattr(union,name)
      if not state.active or state.saturated:
        return
      code = {"pidState":0,"indiState":1,"lqrState":2,"torqueState":3,"angleState":5}.get(name)
      if code is None:
        return
      if code==3:
        a,b = state.desiredLateralAccel,state.actualLateralAccel
        if max(abs(a),abs(b))>2:
          return
      else:
        a,b = state.steeringAngleDesiredDeg,state.steeringAngleDeg
      if not all(math.isfinite(x) for x in (a,b)):
        return
      if self.first is None:
        self.first = ctrl.logMonoTime
      point=[round((ctrl.logMonoTime-self.first)/1e6),code,round(a,4),round(b,4)]
      if code==3 and hasattr(c,"steeringAngleDeg") and hasattr(s,"steer") and all(math.isfinite(v) for v in (c.steeringAngleDeg,s.steer)):
        point.extend([round(c.steeringAngleDeg,3),round(s.steer,3),round(c.vEgo,3)])
      return point
    except Exception:
      return


def score(x,y):
  a,b = sum(x)/len(x),sum(y)/len(y)
  xx = [v-a for v in x]
  yy = [v-b for v in y]
  scale = math.sqrt(sum(v*v for v in xx)*sum(v*v for v in yy))
  return sum(u*v for u,v in zip(xx,yy))/scale if scale else 0.


def estimate(batch):
  times = [r[0] for r in batch]
  x,y = [],[]
  for t in range(times[0],times[0]+25000,50):
    i = max(1,bisect_left(times,t))
    u,v = batch[i-1:i+1]
    f = (t-u[0])/(v[0]-u[0])
    x.append(u[2]+f*(v[2]-u[2]))
    y.append(u[3]+f*(v[3]-u[3]))
  if min(max(x)-min(x),max(y)-min(y)) < (.5 if batch[0][1]==3 else 3):
    return
  scores = [score(x[:-20],y[j:j+len(x)-20]) for j in range(21)]
  k = scores.index(max(scores))
  if k<3 or k==20 or scores[k]<.95 or scores[k]-max(s for i,s in enumerate(scores) if abs(i-k)>=3)<.01:
    return
  return dict(ms=k*50,correlation=round(scores[k],4),method=batch[0][1])


def analyze(rows):
  windows, batch = [],[]
  for row in rows:
    for p in row.get("tracking",[]):
      if p is None:
        batch=[]
        continue
      if batch and (batch[-1][1]!=p[1] or not 10<=p[0]-batch[-1][0]<=120):
        batch=[]
      batch.append(p)
      if p[0]-batch[0][0]>=25000:
        result=estimate(batch)
        if result:
          windows.append(result)
        batch=[]
  values=[w["ms"] for w in windows]
  stable = len(values)>=3 and len({w["method"] for w in windows})==1 and max(values)-min(values)<=100
  return dict(windows=windows,ms=median(values) if stable else None)
