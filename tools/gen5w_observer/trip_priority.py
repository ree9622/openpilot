"""Classify measured episodes for offline review. Does not infer braking cause."""
import math


def finite(x):
  return type(x) in (int,float) and math.isfinite(x)


def episodes(rows):
  events=[]
  run=[]
  measured=0
  def finish():
    if len(run)<2:
      return
    t,h=min(run,key=lambda p:p[1]["accel"])
    minimum=h["accel"]
    if minimum>-2.5:
      return
    context=("브레이크 입력 있음" if any(v.get("brake") is True for _,v in run) else
             "페달 정보 부족" if not all(v.get("brake") is False and v.get("gas") is False for _,v in run) else
             "페달 입력 미관측")
    events.append(dict(start_s=t/1000,first_s=run[0][0]/1000,last_s=run[-1][0]/1000,
                       minimum=minimum,context=context))
  for r in rows:
    if "gps" not in r:
      continue
    h=r.get("health",{})
    t=r["elapsed_ms"]
    if finite(h.get("accel")) and finite(h.get("speed_kph")):
      measured+=1
      if h["speed_kph"]>=10 and -12<=h["accel"]<=-1.5:
        if run and not 250<=t-run[-1][0]<=850:
          finish()
          run=[]
        run.append((t,h))
        continue
    finish()
    run=[]
  finish()
  return events,measured


def classify(rows,report):
  wheel=report["review"]["steering"]
  braking,n=episodes(rows)
  items=[]
  def add(priority,title,metric,t,detail):
    items.append(dict(priority=priority,title=title,metric=metric,start_s=t,detail=detail))
  for e in braking:
    t=e["start_s"]
    near=any(w["candidate"] is True and w["start_s"]<=t<w["start_s"]+5 for w in report["events"])
    detail="최저 {} m/s² · {}".format(e["minimum"],e["context"])
    if near:
      detail+=" · 같은 5초에 단속 후보 관측"
    add(1,"강한 감속 후보","accel",t,detail)
  for alert in wheel["alerts"]:
    swing=alert["kind"]=="swing"
    add(1 if swing else 2,alert["title"],"wheel_deg" if swing else "lane_cm",alert["start_s"],
        "방향 전환 {}회".format(alert["changes"]) if swing else
        "중앙값 {} cm".format(round(alert["median_cm"],1)))
  for w in report["events"]:
    if w["status"] in ("fp","fn"):
      add(2,"단속 오탐" if w["status"]=="fp" else "단속 미탐","speed_kph",w["start_s"],"입력한 정답과 불일치")
  for event in report["review"]["navigation"]["events"]:
    if event["kind"]=="turn_conflict":
      add(2,"회전 방향 상충","speed_kph",event["start_s"],"경로와 안내 대조 필요")
  gaps=[]
  if not report["complete"]:
    gaps.append("종료 기록 없음")
  if report["review"]["link"]["gaps"]:
    gaps.append("통신 공백 있음")
  if not wheel["checked"]:
    gaps.append("조향 검사 가능 구간 없음")
  if n<2:
    gaps.append("감속 표본 부족")
  if report["delay"]["ms"] is None:
    gaps.append("추종 지연 판단 보류")
  if not report["judged"]:
    gaps.append("단속 정답 대조 없음")
  return dict(items=sorted(items,key=lambda e:(e["priority"],e["start_s"])),gaps=gaps,
              braking=braking,acceleration_samples=n,steering_windows=wheel["checked"])
