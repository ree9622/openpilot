"""Build a local nationwide catalogue, retaining cameras with no listed speed."""
import csv
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

from camera_index import inside, road_id

TYPES = {"01": "speed", "02": "signal", "03": "traffic", "04": "parking", "99": "other"}
SECTIONS = {"01": "start", "02": "end"}


def classify(raw, marker):
  parts = {TYPES.get(x.strip().zfill(2), "unknown") for x in raw.split("+")}
  section = SECTIONS.get(marker.strip().zfill(2), "unknown" if marker.strip() else None)
  return "+".join(sorted(parts)), section


def build(source, target):
  if source.resolve() == target.resolve():
    raise ValueError("different paths required")
  counts, kinds, sections = Counter(), Counter(), Counter()
  regions = set()
  with tempfile.TemporaryDirectory(dir=str(target.parent)) as temp:
    path = Path(temp)/"field.db"
    db = sqlite3.connect(str(path))
    try:
      db.execute("PRAGMA user_version=2")
      db.execute("CREATE TABLE cameras(cell INTEGER,lat REAL,lon REAL,road TEXT,dir INTEGER,"
                 "level TEXT,kind TEXT,section TEXT,lim INTEGER)")
      seen = set()
      with source.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
          counts["source"] += 1
          kind, section = classify(row["단속구분"], row["단속구간위치구분"])
          kinds[kind] += 1
          if section:
            sections[section] += 1
          try:
            lat, lon = float(row["위도"]), float(row["경도"])
          except (ValueError, TypeError):
            counts["invalid"] += 1
            continue
          if not inside(lat, lon):
            counts["invalid"] += 1
            continue
          direction = {"01": 1, "02": 2, "03": 3}.get(row["도로노선방향"].strip().zfill(2))
          road = row["도로노선명"].strip()
          key = None if road in ("", "-", "미상", "없음", "기타", "해당없음") else road_id(road)
          raw = row["제한속도"].strip()
          limit = int(raw) if raw.isdecimal() and 10 <= int(raw) <= 130 else None
          # No level in the standard. Never infer one from altitude or place names.
          item = (int(lat*100), lat, lon, key, direction, None, kind, section, limit)
          if item in seen:
            counts["duplicate"] += 1
            continue
          seen.add(item)
          regions.add(row["시도명"])
          db.execute("INSERT INTO cameras VALUES(?,?,?,?,?,?,?,?,?)", item)
      if not seen:
        raise ValueError("no usable cameras")
      db.execute("CREATE INDEX area ON cameras(cell,lon)")
      db.commit()
    finally:
      db.close()
    os.replace(str(path), str(target))
  return dict(counts=counts, indexed=len(seen), regions=len(regions), raw_types=kinds, raw_sections=sections)


if __name__ == "__main__":
  print(json.dumps(build(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True))
