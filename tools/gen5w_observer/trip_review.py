"""Offline screening only. No publishing or control adjustments."""
import math
from collections import Counter
from statistics import median


def lane_measurement(model):
  # Camera frame, positive y to the right. Compare near, middle and far
  # points at common longitudinal positions to reject bends.
  try:
    if not all(.8 <= model.laneLineProbs[i] <= 1 for i in (1, 2)):
      return {}
    left, right = model.laneLines[1], model.laneLines[2]
    centers = []
    for target in (0, 12, 24):
      i = min(range(len(left.x)), key=lambda j: abs(left.x[j]-target))
      if not (abs(left.x[i]-target) <= 2 and abs(left.x[i]-right.x[i]) < .5):
        return {}
      a, b = left.y[i], right.y[i]
      if not (a < 0 < b and 2.8 <= b-a <= 4.4):
        return {}
      centers.append((a+b)/2)
    if max(centers)-min(centers) > .35:
      return {}
    return {"lane_cm": round(-100*centers[0], 1)}
  except (AttributeError, TypeError, IndexError, ValueError):
    return {}


def steering(rows):
  batches = {}
  for r in rows:
    if "gps" in r:
      t = r["elapsed_ms"]
      batches.setdefault(t//10000, []).append((t, r.get("health", {})))
  alerts = []
  checked = 0
  for k, batch in sorted(batches.items()):
    if len(batch)<16 or batch[-1][0]-batch[0][0]<8500 or any(
        not 300 <= b[0]-a[0] <= 850 for a,b in zip(batch,batch[1:])):
      continue
    samples = [s for _,s in batch]
    if not all(s.get("driver_steering") is False and s.get("blinker") is False
               and s.get("cal_status")==1 and s.get("learned_valid") is True
               and s.get("active") is True and 40 <= s.get("speed_kph",0) <= 180
               and abs(s.get("lane_cm",999))<=85 and abs(s.get("wheel_deg",999))<=12
               for s in samples):
      continue
    checked += 1
    wheel = [s["wheel_deg"] for s in samples]
    middle = median(wheel)
    signs = [v>middle for v in wheel if abs(v-middle)>=1.5]
    changes = sum(a!=b for a,b in zip(signs, signs[1:]))
    if changes>=4:
      alerts.append(dict(start_s=k*10,kind="swing",changes=changes,
                         span_deg=round(max(wheel)-min(wheel),2)))
    lane = [s["lane_cm"] for s in samples]
    for direction, name in ((1,"right"),(-1,"left")):
      if sum(direction*x>=30 for x in lane)>=.9*len(lane):
        alerts.append(dict(start_s=k*10,kind=name,median_cm=median(lane)))
  return dict(checked=checked, skipped=len(batches)-checked, alerts=alerts)


def navigation(rows):
  """Compare projection events to observed travel, never to a supposed turn distance."""
  from bisect import bisect_left
  points = [r for r in rows if "gps" in r]
  times = [r["elapsed_ms"] for r in points]
  pending = None
  events = []
  for row in rows:
    t = row.get("elapsed_ms",0)
    action = row.get("turn",{}).get("maneuver")
    if action in ("connected","reset","destination","unknown","gap"):
      pending = None
    elif action in ("left","right"):
      pending = (t,action)
    if "gps" not in row:
      continue
    gps = row["gps"]
    if not ("speed" in gps.get("candidate_types",[]) or gps.get("section") in ("start","end")):
      continue
    result = "no_guidance"
    if (gps.get("status") not in ("consistent","unknown_road_or_direction","unknown_level")
        or gps.get("alignment")!="along" or len(gps.get("nearby_layers",[]))!=1):
      result = "road_hold"
    elif pending and 0<=t-pending[0]<=5000:
      lo,mid,hi = [bisect_left(times,x) for x in (t-5000,t,t+5000)]
      result = "path_hold"
      if (hi<len(points) and times[lo]<=t-4200 and times[hi]<=t+5800
          and all(0<times[j]-times[j-1]<=850 for j in range(lo+1,hi+1))
          and all(p.get("xy") is not None for p in points[lo:hi+1])):
        a,b,c = [points[j]["xy"] for j in (lo,mid,hi)]
        u,v = b[0]-a[0],b[1]-a[1]
        x,y = c[0]-b[0],c[1]-b[1]
        if min(math.hypot(u,v),math.hypot(x,y))>=25:
          angle = math.degrees(math.atan2(u*y-v*x,u*x+v*y))
          if 35<=abs(angle)<=135:
            actual = "left" if angle>0 else "right"
            result = "turn_match" if actual==pending[1] else "turn_conflict"
          elif abs(angle)<15:
            result = "straight"
    start = t//5000*5
    # Preserve the most informative comparison, even if guidance arrived
    # after the first camera sample. Never convert it to a truth label.
    priority = ("no_guidance","path_hold","straight","turn_match","turn_conflict","road_hold")
    if events and events[-1]["start_s"]==start:
      if priority.index(result)<=priority.index(events[-1]["kind"]):
        continue
      events.pop()
    events.append(dict(start_s=start,kind=result))
  return dict(counts=dict(Counter(e["kind"] for e in events)),events=events)


TITLES = {"left":"왼쪽 치우침 후보","right":"오른쪽 치우침 후보","swing":"조향 흔들림 후보",
          "road_hold":"도로·방향 불확실","no_guidance":"최근 회전 안내 없음",
          "path_hold":"경로 판단 보류","straight":"직진 중 회전 예고",
          "turn_match":"회전 방향 일치 · 카메라 재검토","turn_conflict":"회전 방향 상충 · 카메라 재검토"}


def review(rows):
  wheel, nav = steering(rows), navigation(rows)
  for event in wheel["alerts"]+nav["events"]:
    event["title"] = TITLES[event["kind"]]
  end = rows[-1].get("summary",{}).get("end_reason") if rows else None
  link = dict(reason={"sender":"송신 종료","timeout":"연결 시간 초과","size":"파일 한도","duration":"시간 한도",
                      "disabled":"기록 해제"}.get(end,"확인 불가"),
              gaps=sum(r.get("turn",{}).get("maneuver")=="gap" for r in rows),
              resumed=sum(r.get("turn",{}).get("maneuver")=="resumed" for r in rows))
  return dict(steering=wheel,navigation=nav,link=link)
