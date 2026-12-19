"""Synthetic curve review only. No vehicle output, set speed or brake command."""
from dataclasses import dataclass, replace
from math import isfinite
from road_identity import Road, match


@dataclass(frozen=True)
class View:
  speed_ms: float
  distance_m: float
  map_curvature: float
  camera_curvature: float
  confidence: float = .9
  camera_age_ms: float = 50
  map_age_ms: float = 100
  current: Road = Road()
  target: Road = Road()
  fork: bool = False


def review(v):
  if not all(isfinite(x) for x in (v.speed_ms, v.distance_m, v.map_curvature, v.camera_curvature,
                                   v.confidence, v.camera_age_ms, v.map_age_ms)):
    return "invalid"
  if not match(v.current, v.target, v.map_age_ms, v.fork):
    return "road_unknown"
  if not 0 <= v.camera_age_ms <= 150 or not .7 <= v.confidence <= 1:
    return "camera_unknown"
  if not 0 < v.speed_ms <= 60 or not 0 < v.distance_m <= 6 * v.speed_ms:
    return "outside_window"
  a, b = v.map_curvature, v.camera_curvature
  if max(abs(a), abs(b)) > .2:
    return "invalid"
  if a*b < 0 or abs(a-b) > .35 * max(abs(a), abs(b)):
    return "disagree"
  # Arbitrary screening threshold for this synthetic experiment only.
  return "review" if v.speed_ms**2 * min(abs(a), abs(b)) > 2 else "low"


def experiment(classify=review):
  rows = []
  for speed in (10, 15, 20, 25):
    for radius in (50, 100, 200, 500):
      for sign in (-1, 1):
        k = sign/radius
        base = View(speed, 3*speed, k, k)
        for case, view, same_curve in (
          ("aligned", base, True),
          ("noise", replace(base, camera_curvature=.8*k), True),
          ("lost", replace(base, camera_age_ms=450), True),
          ("parallel", replace(base, current=Road(link=41)), False),
          ("opposite", replace(base, camera_curvature=-k), False),
          ("fork", replace(base, fork=True), False),
          ("straight", replace(base, camera_curvature=0), False),
          ("shared_error", base, False)):
          rows.append(dict(case=case, truth=same_curve and speed**2/radius > 2,
                           map_only=speed**2*abs(k)>2, combined=classify(view)=="review"))
  return {method: dict(fp=sum(r[method] and not r["truth"] for r in rows),
                       fn=sum(not r[method] and r["truth"] for r in rows), samples=len(rows))
          for method in ("map_only", "combined")}


if __name__ == "__main__":
  print(experiment())
