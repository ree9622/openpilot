"""Desktop only. Join NTIC directed links to the public camera CSV in Korea Central Belt."""
import csv
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pyogrio
import pyogrio.raw
import shapely as sh
from pyproj import Transformer

LEVEL = {"000":"ground", "001":"elevated", "002":"underpass", "003":"bridge", "004":"tunnel"}


def clean(text):
  return re.sub(r"\s+", "", text or "")


def batches(path, fields):
  n = pyogrio.read_info(path, encoding="CP949")["features"]
  for offset in range(0, n, 60000):
    meta, _, wkb, data = pyogrio.raw.read(path, encoding="CP949", columns=fields,
                                          skip_features=offset, max_features=60000)
    yield sh.from_wkb(wkb), dict(zip(meta["fields"], data))


def prepare(folder):
  project = Transformer.from_crs(4326, 5186, always_xy=True)
  with (folder/"national.csv").open(encoding="utf-8-sig", newline="") as src:
    rows = list(csv.DictReader(src))
  x, y = project.transform([float(r["경도"]) for r in rows], [float(r["위도"]) for r in rows])
  pts = sh.points(x, y)
  tree = sh.STRtree(pts)
  db = sqlite3.connect(":memory:")
  db.execute("create table near(cam,link,road,level,m,deg,from_id,to_id)")
  db.execute("create table nodes(id,name,x,y)")
  counts = Counter()
  for geo, data in batches(folder/"MOCT_NODE.shp", ["NODE_ID","NODE_NAME"]):
    db.executemany("insert into nodes values(?,?,?,?)", zip(data["NODE_ID"],map(clean,data["NODE_NAME"]),
                                                           sh.get_x(geo).tolist(),sh.get_y(geo).tolist()))
  db.execute("create unique index node_key on nodes(id)")
  fields = ["LINK_ID","F_NODE","T_NODE","ROAD_TYPE","ROAD_NAME"]
  for geo, data in batches(folder/"MOCT_LINK.shp", fields):
    counts.update(data["ROAD_TYPE"])
    i,j = tree.query(geo, predicate="dwithin", distance=35)
    lines = geo[i]
    d = sh.line_locate_point(lines, pts[j])
    a = sh.line_interpolate_point(lines, np.maximum(0, d-10))
    b = sh.line_interpolate_point(lines, d+10)
    dx, dy = sh.get_x(b)-sh.get_x(a), sh.get_y(b)-sh.get_y(a)
    bearings = np.degrees(np.arctan2(dx,dy)) % 360
    dist = sh.distance(lines, pts[j])
    db.executemany("insert into near values(?,?,?,?,?,?,?,?)",
                   ((int(k), data["LINK_ID"][l], clean(data["ROAD_NAME"][l]),
                     LEVEL.get(data["ROAD_TYPE"][l]), float(m), float(deg), data["F_NODE"][l],
                     data["T_NODE"][l]) for k,l,m,deg,length in zip(j,i,dist,bearings,np.hypot(dx,dy))
                    if length > 1 and math.isfinite(deg)))
  db.execute("create index camera_links on near(cam)")
  db.execute("create index node_names on nodes(name)")
  db.commit()
  with sqlite3.connect(str(folder/"join.sqlite")) as dest:
    db.backup(dest)
  print(json.dumps(dict(links=counts,nodes=db.execute("select count(*) from nodes").fetchone()[0],
                        matched=db.execute("select count(distinct cam) from near").fetchone()[0])))


if __name__ == "__main__":
  prepare(Path(sys.argv[1]))
