"""Replay a deterministic matrix of synthetic routes against C2's readers."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math

from replay import live, saved


LAT, LON = 36.123, 128.456
METERS_PER_LATITUDE_DEGREE = 111_195
METERS_PER_LONGITUDE_DEGREE = 111_195 * math.cos(math.radians(LAT))
ADDRESS = "192.0.2.1"
TIMES = (0, 1, 2, 2.1, 4, 4.1, 5, 8)
TRIALS = 128


@dataclass(frozen=True)
class Route:
  name: str
  on_route: bool = True
  lateral: float = 0
  heading: int = 0
  reported_accuracy: float = 2
  position_error: float = 0
  outage: bool = False
  turn_during_outage: bool = False
  upstream_wrong_road: bool = False
  control_address_allowed: bool = True


ROUTES = (
  Route("국도 동일 방향"),
  Route("평행도로 6미터", on_route=False, lateral=6),
  Route("평행도로 12미터", on_route=False, lateral=12),
  Route("고가와 지상 도로 겹침", on_route=False),
  Route("직각 교차로", on_route=False, heading=90),
  Route("비스듬한 교차로", on_route=False, heading=20),
  Route("맞은편 차로", on_route=False, heading=180),
  Route("보고된 위치 오차 12미터", reported_accuracy=12),
  Route("가로 위치 편향 10미터", position_error=10),
  Route("통신 끊김과 복구", outage=True),
  Route("통신 끊김 중 다른 도로로 전환", outage=True, turn_during_outage=True),
  Route("송신 쪽 도로 판정 오류", on_route=False, lateral=6, upstream_wrong_road=True),
  Route("제어 허용 목록에 없는 주소", control_address_allowed=False),
)


def coordinates(east, north):
  return LAT + north / METERS_PER_LATITUDE_DEGREE, LON + east / METERS_PER_LONGITUDE_DEGREE


def replay_trip(route, trial):
  source = "naver-map" if trial % 2 == 0 else "tmap"
  kind = (1, 3, 22)[trial % 3]
  limit = (40, 50, 60, 70)[trial % 4]
  distance = 86 + (trial % 17) * .5
  target_lat, target_lon = coordinates(route.lateral, distance)
  grid = saved.load_points([dict(source=source, kind=kind, limit=limit,
                                 lat=target_lat, lon=target_lon, heading=0)])
  session = live.Session(ADDRESS, 0)
  allowed = (ADDRESS,) if route.control_address_allowed else ()
  selected = None

  for phase, now in enumerate(TIMES):
    crossed = phase == len(TIMES) - 1
    turned = route.turn_during_outage and phase > 0
    on_route = route.on_route and not turned
    expected = on_route and not crossed
    # Orthogonal routes start at the crossing and continue away along their own heading.
    progress = 110 if crossed else (10 + trial % 4) * now
    heading = 90 if turned else route.heading
    angle = math.radians(heading)
    lat, lon = coordinates(progress * math.sin(angle) + route.position_error, progress * math.cos(angle))
    # The last packet is at time zero in outage cases, with a new packet at recovery.
    deliver = not route.outage or phase in (0, 6, 7)
    if deliver:
      data = dict(vpPosPointLat=lat, vpPosPointLon=lon, nRoadLimitSpeed=limit)
      if not crossed and (on_route or route.upstream_wrong_road):
        data.update(nSdiType=kind, nSdiDist=distance - progress, nSdiSpeedLimit=limit)
      session.feed(dict(source=source, simulation=False, navi_state=dict(
        instance_id="synthetic-route", sequence=phase, active=True), rgdata=data), now)

    selected, packet = live.snapshot([session], selected, now, False, allowed)
    live_alert = bool(packet.get("bumpDistance")) if kind == 22 else bool(packet.get("cameraDistance"))
    _, camera_distance, bump_distance = saved.nearby(grid, lat, lon, heading, route.reported_accuracy, 15)
    # Ground truth is set by the route and phase, independently of reader output.
    east, north = saved.displacement(lat, lon, target_lat, target_lon)
    yield dict(fix_heading=heading, fix_accuracy=route.reported_accuracy,
               point_lateral=east * math.cos(angle) - north * math.sin(angle),
               last_guidance=session.guidance_at, route=route.name, trip=trial, elapsed=now, source=source, kind=kind,
               expected=expected, control_expected=expected and route.control_address_allowed,
               live=live_alert, supplement=bool(bump_distance if kind == 22 else camera_distance),
               live_control_candidate=live_alert and bool(packet.get("speedControlAllowed")))


def evaluate():
  return [row for route in ROUTES for trial in range(TRIALS) for row in replay_trip(route, trial)]


OUTPUTS = {"live": "expected", "supplement": "expected", "live_control_candidate": "control_expected"}
OUTCOMES = {(True, True): "tp", (False, True): "fp", (True, False): "fn", (False, False): "tn"}


def summarize(rows):
  groups = {"total": {output: Counter(dict.fromkeys(OUTCOMES.values(), 0)) for output in OUTPUTS}}
  for row in rows:
    if row["route"] not in groups:
      groups[row["route"]] = {output: Counter(dict.fromkeys(OUTCOMES.values(), 0)) for output in OUTPUTS}
    for output, expected in OUTPUTS.items():
      result = OUTCOMES[row[expected], row[output]]
      groups["total"][output][result] += 1
      groups[row["route"]][output][result] += 1
  return dict(trips=len(ROUTES) * TRIALS, samples=len(rows), results=groups)


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--details", action="store_true", help="Include every evaluated sample")
  args = parser.parse_args()
  rows = evaluate()
  result = summarize(rows)
  if args.details:
    result["details"] = rows
  print(json.dumps(result, ensure_ascii=False, indent=2))
