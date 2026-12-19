"""Synthetic stacked roads. Same 2-D coordinates for positives and negatives."""
import json
import math
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from field_gps import FieldIndex


def simulate():
  stats = {}
  with tempfile.TemporaryDirectory() as temp:
    path = Path(temp)/"sim.db"
    db = sqlite3.connect(str(path))
    db.execute("PRAGMA user_version=2")
    db.execute("CREATE TABLE cameras(cell,lat,lon,road,dir,level,kind,section,lim)")
    db.commit()
    idx = FieldIndex(path)
    try:
      for name, way, level, camera_way, camera_level in (
          ("same", 1, "ground", 1, "ground"),
          ("elevated", 1, "ground", 1, "elevated"),
          ("under_elevated", 1, "elevated", 1, "ground"),
          ("tunnel", 1, "ground", 1, "tunnel"),
          ("above_tunnel", 1, "tunnel", 1, "ground"),
          ("opposite", 1, "ground", 2, "ground"),
          ("both", 1, "ground", 3, "ground"),
          ("level_missing", 1, "ground", 1, None),
          ("gps_only", None, None, 1, None)):
        db.execute("DELETE FROM cameras")
        db.execute("INSERT INTO cameras VALUES(3700,37.0,127.0,'r',?,?,'speed',NULL,60)",
                   (camera_way, camera_level))
        db.commit()
        counts = Counter()
        for degrees in range(0, 360, 15):
          a = math.radians(degrees)
          for ahead in (25, 100, 300, 550):
            for cross in (-12, -6, 0, 6, 12):
              lat = 37 - (ahead*math.cos(a)-cross*math.sin(a))/111195
              lon = 127 - (ahead*math.sin(a)+cross*math.cos(a))/(111195*math.cos(math.radians(lat)))
              fix = lat, lon, degrees, 6
              baseline = idx.lookup(fix)
              if "candidate_types" in baseline:
                counts["geometry"] += 1
              result = idx.lookup(fix, ("r" if way else None, way, level))
              if result["excluded"]:
                counts["excluded"] += 1
              elif "reference_kph" in result:
                counts["consistent"] += 1
              else:
                counts["held"] += 1
        stats[name] = dict(counts)
    finally:
      idx.db.close()
      db.close()
  return stats


if __name__ == "__main__":
  print(json.dumps(simulate(), sort_keys=True))
