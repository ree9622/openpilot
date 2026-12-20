"""Read-only low-speed observations. No car messages published or settings written."""
import math


def num(x):
  return round(x,3) if type(x) in (float,int) and math.isfinite(x) else None


class StopCapture:
  def __init__(self,messaging,clock):
    self.clock,self.m=clock,messaging
    self.socks={}
    self.mode=None
    self.next=0
    for k in ("carState","radarState","longitudinalPlan","carControl","carParams"):
      try:
        self.socks[k]=messaging.sub_sock(k,conflate=True)
      except Exception:
        pass

  def sample(self,elapsed):
    now=self.clock()
    if now<self.next:
      return
    self.next=now+.09
    def get(k):
      try:
        ev=self.m.recv_one_or_none(self.socks[k])
        if ev is not None and ev.valid and 0<=now-ev.logMonoTime/1e9<=.15:
          return getattr(ev,k)
      except Exception:
        pass
    cp=get("carParams")
    if cp is not None:
      self.mode=getattr(cp,"openpilotLongitudinalControl",None)
    c=get("carState")
    if c is None or not 0<=getattr(c,"vEgoRaw",float("inf"))<=6:
      return
    r=get("radarState")
    p=get("longitudinalPlan")
    cc=get("carControl")
    lead=r.leadOne if r is not None else None
    state=str(cc.actuators.longControlState) if cc is not None else ""
    return [round(elapsed*1000),num(c.vEgoRaw),num(c.vEgo),c.standstill,c.brakePressed,c.gasPressed,
            c.cruiseState.enabled,c.cruiseState.standstill,num(getattr(c,"radarDistance",None)),
            lead.status if lead is not None else None,num(lead.dRel) if lead and lead.status else None,
            num(lead.vLead) if lead and lead.status else None,p.hasLead if p is not None else None,
            num(p.speeds[-1]) if p is not None and len(p.speeds) else None,
            state if state in ("off","pid","stopping","starting") else None,
            num(cc.actuators.accel) if cc is not None else None,
            num(cc.actuatorsOutput.accel) if cc is not None else None,num(c.aEgo),self.mode,
            cc.enabled if cc is not None else None]


def analyze(rows):
  history=[]
  events=[]
  samples=0
  modes=set()
  for row in rows:
    for x in row.get("slow",[]):
      if not isinstance(x,list) or len(x)!=20 or num(x[0]) is None or num(x[1]) is None:
        history=[]
        continue
      samples+=1
      if isinstance(x[18],bool):
        modes.add(x[18])
      if history and not 0<x[0]-history[-1][0]<=250:
        history=[]
      history=[v for v in history if v[0]>=x[0]-5000]
      if history and x[4] is True and history[-1][4] is False:
        pre=history[-1]
        if .1<=pre[1]<=4.2 and pre[3] is False and pre[5] is False:
          near=[v for v in history if v[0]>=x[0]-1500]
          still=[v for v in near if v[9] is True and num(v[10]) is not None and 0<v[10]<=25
                 and num(v[11]) is not None and abs(v[11])<=.5]
          shrinking=bool(len(still)>=3 and still[-1][0]-still[0][0]>=300 and
                         all(b[0]-a[0]<=250 and abs(b[10]-a[10])<=1.5 for a,b in zip(still,still[1:]))
                         and still[0][10]-still[-1][10]>=.3)
          lost=bool(still and pre[9] is False)
          title=("정지 추정 앞차 접근 중 브레이크" if shrinking and still[-1] is pre else
                 "앞차 추적 해제 뒤 브레이크" if lost else "저속 브레이크 · 앞차 상황 미확인")
          mode={True:"콤마 종방향 설정",False:"순정 종방향 설정"}.get(pre[18],"제어 설정 미수신")
          def show(v):
            return "미수신" if v is None else str(v)
          detail=f"{mode} · 직전 바퀴 {pre[1]*3.6:.1f}㎞/h · 앞차 {show(pre[10])}m"
          if pre[2]==0:
            detail+=" · 계기판 속도 0"
          if not any(v[6] or v[19] for v in near):
            detail+=" · 보조 작동 미확인"
          events.append(dict(t=x[0]/1000,title=title,detail=detail,trace=history+[x],
                             closing=shrinking and still[-1] is pre,lost=lost))
      history.append(x)
  return dict(samples=samples,events=events,modes=sorted(modes))
