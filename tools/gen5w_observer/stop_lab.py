"""Offline state replay on invented inputs. No vehicle or messaging dependencies."""
import ast
import csv
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace as Obj

S=Obj(off="off",pid="pid",starting="starting",stopping="stopping")
CP=Obj(vEgoStopping=.8,vEgoStarting=.8,startingState=False)
PINS={"personal.py":"9744c2b492775266218f88ce88ab89ead361c23fa8395876f4494a1f60a6e0f5",
      "commaai-longcontrol.py":"3496d0fb33fa02b1c5bcca94d9bb6ac6758004a16d6bbd830a42e3ea6de33fef",
      "ajouatom-longcontrol.py":"7c011540040a9a34dcf277649ed43ae923e3852c3ca9c7a34b0167f30162c2ad"}
CASES=("정지 요청 유지","정지 요청 없음","추적 해제와 요청 소실","계획만 앞차 누락","거리 신호 없음",
       "계기판만 영","감속 중 요청","정지 요청 순간 소실","목표 속도 반등","크루즈 정지 신호","추적만 해제","완전 정지 대조","입력 직전 추적 해제")


def load(folder):
  functions=[]
  for name,sha in PINS.items():
    raw=(folder/name).read_bytes().replace(b"\r\n",b"\n")
    if hashlib.sha256(raw).hexdigest()!=sha:
      raise ValueError(name)
    module=ast.parse(raw)
    module.body=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=="long_control_state_trans"]
    env={"LongCtrlState":S,"__builtins__":{}}
    exec(compile(module,name,"exec"),env)
    functions.append(env["long_control_state_trans"])
  return functions


def inputs(case,i):
  t=i/100
  v=max(.6,1.2-.6*t)
  gap=7.5-(1.2*t-.3*t*t if t<1 else .9+.6*(t-1))
  accel=-.6 if t<1 else 0
  # Prescribed creeping trace with a stationary target. Brake edge excluded.
  if case==11 and t>=3:
    dt=min(t-3,1)
    v=.6*(1-dt)
    gap=5.4-.6*dt+.3*dt*dt
    accel=-.6 if t<4 else 0
  seen=not ((case in (2,10) and t>=2) or (case==12 and t>=6.5))
  request=t>=3 and case not in (1,2,3,4,5,9,10)
  if case==6:
    request=t>=.2
  if case==12:
    request=False
  if case==7 and 4<=t<4.4:
    request=False
  future=0 if request else .8
  if case==8 and 6<=t<6.2:
    future=1.0
  return Obj(t=t,wheel=v,ego=0 if case==5 and t>=2 else v,gap=round(gap,5),
             accel=accel,seen=seen,plan=not((case in (2,3) and t>=2) or (case==12 and not seen)),
             radar=0 if case==4 else gap,request=request,future=future,target=v,
             hold=(case==9 and t>=2) or (case==11 and t>=4))


def step(fns,previous,x,dist=3.8):
  stop=x.plan and x.seen and (x.gap<=dist if 1<x.radar<=149 else x.gap<6)
  lead=Obj(status=x.seen,dRel=x.gap)
  return (fns[0](CP,True,previous[0],x.ego,x.target,x.future,False,x.hold,stop,False),
          fns[1](True,previous[1],x.request,False,x.hold),
          fns[2](CP,True,previous[2],x.ego,x.request,False,x.hold,x.accel,-.5,Obj(leadOne=lead)))


def simulate(fns,case):
  prev=(S.pid,)*3
  for i in range(700):
    x=inputs(case,i)
    prev=step(fns,prev,x)
    yield x,prev


def brake_replay(case):
  from stop_review import analyze
  samples=[]
  for i in range(0,701,10):
    x=inputs(case,i)
    samples.append([i*10,x.wheel,x.ego,x.wheel<.1,i==700,False,True,x.hold,x.radar,x.seen,
                    x.gap if x.seen else None,0 if x.seen else None,x.plan,x.future,None,None,None,x.accel,None,True])
  return analyze([{"slow":samples}])["events"]


def main(folder):
  import json
  fns=load(folder)
  charts=[]
  with (folder/"BRAKE.csv").open("w",encoding="utf-8-sig",newline="") as b:
    w=csv.writer(b)
    w.writerow(["조건","입력 시각","바퀴 속력","앞차와 모의 간격","진단 결과"])
    for case,label in enumerate(CASES):
      x=inputs(case,700)
      events=brake_replay(case)
      w.writerow([label,7,x.wheel,x.gap,events[0]["title"] if events else "이동 중 입력 없음"])
  with (folder/"STOPS.csv").open("w",encoding="utf-8-sig",newline="") as f,(folder/"TRACE.csv").open("w",encoding="utf-8-sig",newline="") as g:
    w,z=csv.writer(f),csv.writer(g)
    w.writerow(["조건","비교 대상","첫 정지 처리 초","첫 전환 거리","정지 처리 이탈 횟수","종료 상태","입력 종료 속력"])
    z.writerow(["조건","초","바퀴 속력","입력 속력","간격","가속도","앞차 추적","계획 앞차","거리 신호","정지 요청","미래 목표","현재 목표","크루즈 정지","개인판","오픈파일럿","당근파일럿"])
    for case,label in enumerate(CASES):
      series=list(simulate(fns,case))
      charts.append(dict(label=label,trace=[[x.t,x.gap,round(x.wheel*3.6,2),x.seen,x.request,
                        *[int(v==S.stopping) for v in s]] for x,s in series]))
      for x,states in series:
        z.writerow([label,*[round(k,5) if type(k)==float else k for k in vars(x).values()],*states])
      for j,name in enumerate(("개인판","오픈파일럿","당근파일럿")):
        first=next((x for x,s in series if s[j]==S.stopping),None)
        exits=sum(a[j]==S.stopping and b[j]!=S.stopping for (_,a),(_,b) in zip(series,series[1:]))
        w.writerow([label,name,first.t if first else "없음",first.gap if first else "",exits,series[-1][1][j],series[-1][0].wheel])


  template=Path(__file__).with_name("stop_lab.html").read_text(encoding="utf8")
  (folder/"REVIEW.html").write_text(template.replace("__DATA__",json.dumps(charts,separators=(",",":"))),encoding="utf8")


if __name__=="__main__":
  main(Path(sys.argv[1]))
