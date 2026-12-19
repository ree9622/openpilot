"""Offline comparisons only. Never infer the reason for a state change."""
import math

HINTS = {"buttonCancel":"취소 버튼", "pedalPressed":"페달 경고", "cruiseDisabled":"크루즈 해제",
         "controlsMismatch":"제어 상태 불일치", "steerUnavailable":"조향 불가",
         "canError":"차량 통신 오류", "driverDistracted":"운전자 주의 경고"}


def transitions(rows):
  items = []
  previous = {}
  last = None
  failures = enabled = speeds = 0
  for row in rows:
    if "gps" not in row:
      continue
    t = row["elapsed_ms"]
    h = row.get("health", {})
    failures += int(bool(h.get("read_failures")))
    if last is not None and 0 < t-last <= 850:
      if all(type(x.get("assist_enabled")) is bool for x in (previous,h)):
        enabled += 1
        if previous["assist_enabled"] and not h["assist_enabled"]:
          hints = [label for key,label in (("brake","브레이크"),("gas","가속 페달")) if h.get(key) is True]
          if h.get("hint") in HINTS:
            hints.append(HINTS[h["hint"]])
          items.append(dict(t=t/1000, metric="speed_kph", title="주행 보조 해제", detail=" · ".join(hints) or "동시 신호 미확인"))
      a,b = previous.get("set_kph"),h.get("set_kph")
      if all(type(v) in (int,float) and math.isfinite(v) and 1<=v<=200 for v in (a,b)):
        speeds += 1
        if abs(b-a)>=.99:
          detail = f"{a:.1f} → {b:.1f} ㎞/h"
          if row["gps"].get("candidate_types"):
            detail += " · 카메라 후보 동시 관측"
          items.append(dict(t=t/1000, metric="set_kph", title="설정 속도 변경", detail=detail))
    previous,last = h,t
  return dict(items=items, failures=failures, assist_pairs=enabled, speed_pairs=speeds)
