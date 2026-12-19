"""Comma 2 offline observer. No publisher, vehicle interface or location output."""
import argparse
import json
import re



def report_events(lines):
  for line in lines:
    if "AA: rerouting" in line:
      yield {"kind": "reroute"}
      continue
    match = re.search(r"\bAA: turn ev (\d{1,6}) side (\d{1,6}) angle (-?\d{1,6}) -> icon (\d{1,6})(?!\d)", line)
    if not match:
      continue
    fields = dict(zip(("ev", "aa_side", "aa_angle", "aa_icon"), map(int, match.groups())))
    dist = re.match(r"\s+(?:near\s+)?display \d+ bar \d+ d (\d{1,6})(?=\s|$)", line[match.end():])
    if dist:
      fields["aa_d"] = int(dist.group(1))
    yield {"kind": "aa", "fields": fields}


def convert(event):
  kind = event.get("kind")
  if kind not in ("aa", "reroute"):
    return None
  if "age_ms" in event and (type(event["age_ms"]) is not int or not -500 <= event["age_ms"] <= 2500):
    raise ValueError("stale event")
  result = {"schema": "c2.nav.observation.1", "maneuver": "reset", "raw_distance": None,
            "angle_deg": None, "verified": False}
  if kind == "reroute":
    return result
  fields = event["fields"]
  for key in ("ev", "aa_side", "aa_angle", "aa_d"):
    if key in fields and (type(fields[key]) is not int or abs(fields[key]) > 999999):
      raise ValueError("invalid numeric field")
  ev, side = fields.get("ev"), fields.get("aa_side")
  angle, dist = fields.get("aa_angle"), fields.get("aa_d")
  # AOSP enum interpretation only. A negative angle is a missing value.
  name = "unknown"
  if ev == 4:
    name = {1: "left", 2: "right"}.get(side, "unknown")
  elif ev == 19:
    name = "destination"
  result.update(maneuver=name, event_code=ev, side_code=side,
                raw_distance=dist if dist is not None and dist >= 0 else None,
                angle_deg=angle if angle is not None and 0 <= angle < 360 else None)
  return result


def stream(events, index=None):
  last = -1
  for event in events:
    if "seq" in event:
      seq = event["seq"]
      if type(seq) is not int or not last < seq <= 1000000:
        raise ValueError("invalid sequence")
      last = seq
    obs = convert(event)
    if obs is None:
      continue
    if "seq" in event:
      obs["seq"] = last
    obs["camera"] = {"status": "no_index"}
    if index is not None:
      obs["camera"] = index.lookup(event.get("fix") if event["kind"] == "aa" else None)
    yield obs


if __name__ == "__main__":
  parser = argparse.ArgumentParser()
  parser.add_argument("input")
  parser.add_argument("--report", action="store_true")
  parser.add_argument("--db")
  args = parser.parse_args()
  index = None
  if args.db:
    from camera_index import CameraIndex
    index = CameraIndex(args.db)
  with open(args.input, encoding="utf-8-sig", errors="replace") as f:
    events = report_events(f) if args.report else (json.loads(line) for line in f)
    for obs in stream(events, index):
      print(json.dumps(obs, allow_nan=False))
