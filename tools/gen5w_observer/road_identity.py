"""Replay with hypothetical map observations. No map identifiers exist in legacy packets."""
from dataclasses import dataclass, replace
import json

from road_matrix import Route, ROUTES, TRIALS, OUTPUTS, replay_trip, summarize
from road_validation import filtered_rows


@dataclass(frozen=True)
class Road:
  parcel: int = 20
  link: int = 30
  direction: int = 0
  overpass: int = 0
  underpass: int = 0


def match(current, target, age_ms, unresolved_fork=False):
  # A reachable exit is not evidence that the driver took it.
  if unresolved_fork or not 0 <= age_ms <= 2500:
    return False
  for road in (current, target):
    if (not isinstance(road, Road) or any(type(n) is not int or n < 0 for n in vars(road).values())
        or road.direction > 1 or road.overpass + road.underpass > 1):
      return False
  return current == target


BASE = Road()
OTHER = replace(BASE, link=31)
EXTRA = [
  (Route("하부 도로", on_route=False, upstream_wrong_road=True), replace(BASE, underpass=1), False),
  (Route("상부 도로", on_route=False, upstream_wrong_road=True), replace(BASE, overpass=1), False),
  (Route("평행도로 1미터", lateral=1, on_route=False, upstream_wrong_road=True), OTHER, False),
  (Route("분기 이탈", on_route=False, upstream_wrong_road=True), replace(BASE, parcel=21), False),
  (Route("분기 미확정"), BASE, True),
  (Route("분기 본선"), BASE, False),
  (Route("같은 경로의 다음 링크"), OTHER, False),
  (Route("반대 방향 오배정", on_route=False, upstream_wrong_road=True), replace(BASE, direction=1), False),
]


def experiment(extended=False, missing=False):
  cases = [(route, BASE, False) for route in ROUTES]
  cases[3] = (ROUTES[3], replace(BASE, overpass=1), False)
  cases[11] = (ROUTES[11], OTHER, False)
  if extended:
    cases = EXTRA
  before, after, advisory = [], [], []
  for route, observed, fork in cases:
    for trial in range(TRIALS):
      rows, _ = filtered_rows(list(replay_trip(route, trial)))
      before.extend(rows)
      for row in rows:
        # Independently inject missing, stale and common-mode map faults.
        variant = trial % 8
        current = BASE if variant == 0 else observed
        target = None if missing or variant == 1 else BASE
        age = 3000 if variant == 2 else 100
        valid = match(current, target, age, fork)
        # For display only retain prior alerts when evidence is unavailable.
        unknown = target is None or age > 2500 or fork
        advisory.append(dict(row, **{key: row[key] and (valid or unknown)
                                     for key in ("live", "supplement")}))
        after.append(dict(row, **{key: row[key] and valid for key in OUTPUTS}))
  display = summarize(advisory)["results"]["total"]
  display.pop("live_control_candidate")
  return dict(advisory=display, trips=len(cases)*TRIALS, samples=len(before),
              before=summarize(before)["results"]["total"], after=summarize(after)["results"]["total"])


if __name__ == "__main__":
  print(json.dumps(dict(original=experiment(), extra=experiment(True)), indent=2))
