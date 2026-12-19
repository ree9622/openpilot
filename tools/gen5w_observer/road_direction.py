"""Estimate camera travel direction only from an unambiguous local named node and link tangent."""
import csv
import json
import math
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from camera_index import road_id
from field_build import build, classify


def arrows(place):
  s = re.sub(r"[-=]+>|⇒|➜|▶", "→", place)
  if "양방향" in s or "↔" in s or s.count("→")+s.count("←") > 1:
    return None, None
  if "→" in s or "←" in s:
    a, b = re.split("[→←]", s)
    a = re.split(r"[(（,\[]", a)[-1]
    b = re.split(r"[)）,;\]]", b)[0]
    return (b, a) if "←" in s else (a, b)
  match = re.search(r"[(（]([^()（）,]{2,25}?)(?:방향|방면)[)）]", s)
  return None, match[1] if match else None


def angle(a, b):
  return abs((a-b+180) % 360-180)


def direction(db, place, x, y, links):
  start, end = arrows(place)
  hints = []
  for label, sign in ((start,-1),(end,1)):
    label = re.sub(r"(방면|방향)$", "", re.sub(r"\s+", "", label or ""))
    if len(label) < 3:
      continue
    pts = [(a-x,b-y) for a,b in db.execute(
      "select x,y from nodes where name=? and x between ? and ? and y between ? and ?",
      (label,x-5000,x+5000,y-5000,y+5000)) if math.hypot(a-x,b-y) <= 5000]
    # A divided intersection commonly has several node IDs. Require a tight cluster.
    if pts:
      cx, cy = (sum(col)/len(pts) for col in zip(*pts))
      spread = max(math.hypot(u-cx,v-cy) for u,v in pts)
      if spread <= 55 and math.hypot(cx,cy) >= max(45, 4*spread):
        hints.append(math.degrees(math.atan2(sign*cx,sign*cy)) % 360)
  if not hints or (len(hints)==2 and angle(*hints)>35):
    return None, 0
  compatible = [deg for deg in links if all(angle(deg,h) <= 25 for h in hints)]
  if not compatible or any(angle(a,b)>18 for a in compatible for b in compatible):
    return None, 0
  return round(math.degrees(math.atan2(sum(math.sin(math.radians(a)) for a in compatible),
                                       sum(math.cos(math.radians(a)) for a in compatible)))) % 360, len(hints)


def enrich(folder, target):
  from pyproj import Transformer
  project = Transformer.from_crs(4326, 5186, always_xy=True)
  src = folder/"national.csv"
  build(src, target)
  db = sqlite3.connect(str(folder/"join.sqlite"))
  out = sqlite3.connect(str(target))
  out.execute("alter table cameras add column heading integer")
  out.execute("alter table cameras add column evidence integer")
  out.execute("alter table cameras add column layers text")
  out.execute("create index exact on cameras(lat,lon)")
  stats = Counter()
  matches = defaultdict(list)
  with src.open(encoding="utf-8-sig", newline="") as f:
    for i,row in enumerate(csv.DictReader(f)):
      lat, lon = float(row["위도"]), float(row["경도"])
      key = re.sub(r"\s+", "", row["도로노선명"])
      place = row["설치장소"]
      if any(arrows(place)):
        stats["text_hint"] += 1
      if key in ("", "-", "미상", "없음", "기타", "해당없음"):
        continue
      near = list(db.execute("select road,level,m,deg from near where cam=?", (i,)))
      same = [r for r in near if r[0]==key and r[2]<=25]
      if same:
        stats["road_name"] += 1
      levels = {r[1] for r in near}
      if len(levels)>1:
        stats["mixed_levels"] += 1
      level = same[0][1] if same and len(levels)==1 else None
      deg, quality = (direction(db, place, *project.transform(lon,lat), [r[3] for r in same])
                      if same and level else (None,0))
      kind,section = classify(row["단속구분"],row["단속구간위치구분"])
      ref = (lat,lon,road_id(key),int(row["도로노선방향"]),kind,section,int(row["제한속도"]) or None)
      matches[ref].append((level,deg,quality,"+".join(sorted(v for v in levels if v))))
  for ref, candidates in matches.items():
    if len(set(candidates))!=1:
      stats["conflict"] += 1
      continue
    level,deg,quality,layers = candidates[0]
    if not layers:
      continue
    n = out.execute("update cameras set level=?,heading=?,evidence=?,layers=? where lat=? and lon=? and road=? and dir=? "
                    "and kind=? and section is ? and lim is ?", (level,deg,quality,layers)+ref).rowcount
    stats[level or "uncertain"] += n
    if quality:
      stats["two_ends" if quality==2 else "one_end"] += n
  out.execute("drop index exact")
  out.commit()
  out.execute("vacuum")
  out.close()
  db.close()
  return dict(stats)


if __name__ == "__main__":
  print(json.dumps(enrich(Path(sys.argv[1]), Path(sys.argv[2])), sort_keys=True))
