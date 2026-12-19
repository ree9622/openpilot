"""Build offline fixed-camera reference. Road direction is a code, never a compass bearing."""
import argparse
import csv
import datetime
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path


def road_id(name):
  return hashlib.sha256("".join(name.split()).encode()).hexdigest()


def inside(lat, lon):
  return 32 <= lat <= 39 and 124 <= lon <= 132


def build(source, target):
  source, target = Path(source), Path(target)
  if source.resolve() == target.resolve():
    raise ValueError("different paths required")
  count = Counter()
  areas = set()
  with tempfile.TemporaryDirectory(dir=str(target.parent)) as folder:
    tmp = Path(folder) / "index.db"
    db = sqlite3.connect(str(tmp))
    try:
      db.execute("CREATE TABLE points(lat REAL,lon REAL,road TEXT,direction INTEGER,"
                 "kind TEXT,lim INTEGER,day TEXT,section TEXT, UNIQUE(lat,lon,road,direction,kind,lim,day,section))")
      with source.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
          count["rows"] += 1
          areas.add(row["시도명"])
          try:
            lat, lon = float(row["위도"]), float(row["경도"])
            direction = int(row["도로노선방향"])
            limit = int(row["제한속도"])
            day = datetime.datetime.strptime(row["데이터기준일자"], "%Y-%m-%d").date()
          except (TypeError, ValueError):
            count["invalid"] += 1
            continue
          if not inside(lat, lon) or direction not in (1, 2, 3) or not 10 <= limit <= 130:
            count["excluded"] += 1
            continue
          road = row["도로노선명"].strip()
          if road in ("", "-", "미상", "없음", "기타", "해당없음"):
            count["no_road"] += 1
            continue
          kind = row["단속구분"]
          if not re.fullmatch(r"\d{1,2}(?:\+\d{1,2})*", kind):
            count["invalid"] += 1
            continue
          changed = db.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?,?,?)",
                               (lat, lon, road_id(road), direction, kind, limit, str(day),
                                row["단속구간위치구분"])).rowcount
          count["indexed" if changed else "duplicate"] += 1
      if not count["indexed"]:
        raise ValueError("empty index")
      db.execute("CREATE INDEX nearby ON points(road,direction,lat)")
      db.commit()
    finally:
      db.close()
    os.replace(str(tmp), str(target))
  count["regions"] = len(areas)
  return dict(count)


class CameraIndex:
  def __init__(self, path):
    self.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)

  def lookup(self, fix):
    if not isinstance(fix, dict):
      return {"status": "no_fix"}
    keys = ("lat", "lon", "bearing", "accuracy_m", "age_ms", "direction_code")
    if any(type(fix.get(k)) not in (float, int) or not math.isfinite(fix[k]) for k in keys):
      return {"status": "invalid_fix"}
    lat, lon, bearing, acc, age, direction = (fix[k] for k in keys)
    if not inside(lat, lon) or not 0 <= bearing < 360 or not 0 < acc <= 15 or not 0 <= age <= 1500:
      return {"status": "invalid_fix"}
    road = fix.get("road")
    if not isinstance(road, str) or not road.strip() or direction not in (1, 2, 3):
      return {"status": "unknown_road"}
    theta = math.radians(bearing)
    hits = []
    for y, x, kind, limit, day, section in self.db.execute(
        "SELECT lat,lon,kind,lim,day,section FROM points WHERE road=? AND direction=? AND lat BETWEEN ? AND ?",
        (road_id(road), direction, lat-.006, lat+.006)):
      north = (y-lat)*111195
      east = (x-lon)*111195*math.cos(math.radians(lat))
      ahead = north*math.cos(theta) + east*math.sin(theta)
      lateral = abs(east*math.cos(theta) - north*math.sin(theta))
      if max(10, acc) < ahead <= 600 and lateral <= 16:
        hits.append((ahead, kind, limit, day, bool(section)))
    if not hits:
      return {"status": "no_match"}
    if len(hits) > 1:
      return {"status": "ambiguous", "count": len(hits)}
    ahead, kind, limit, day, section = hits[0]
    return {"status": "reference_only", "ahead_m": round(ahead), "type_code": kind,
            "listed_kph": limit, "data_date": day, "section_marker": section,
            "speed_enforcement_verified": False}


if __name__ == "__main__":
  parser = argparse.ArgumentParser()
  parser.add_argument("source")
  parser.add_argument("target")
  args = parser.parse_args()
  print(json.dumps(build(args.source, args.target)))
