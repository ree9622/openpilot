"""Synthetic northbound fixes 100 m south of each positive-limit row. No driving data."""
import csv
import sys
from collections import Counter
from pathlib import Path

from camera_index import CameraIndex
from turn_feed import stream


def replay(root):
  idx = CameraIndex(root / "c2.db")
  counts, regions, all_regions = Counter(), set(), set()
  try:
    with (root / "national.csv").open(encoding="utf-8-sig", newline="") as f:
      for row in csv.DictReader(f):
        if int(row["제한속도"]) <= 0:
          continue
        all_regions.add(row["시도명"])
        fix = dict(lat=float(row["위도"])-100/111195, lon=float(row["경도"]), bearing=0,
                   accuracy_m=5, age_ms=30, road=row["도로노선명"],
                   direction_code=int(row["도로노선방향"]))
        event = dict(kind="aa", fields={"ev": 4, "aa_side": 1}, fix=fix)
        entry = next(stream([event], idx))["camera"]
        counts[entry["status"]] += 1
        if entry["status"] == "reference_only":
          regions.add(row["시도명"])
          if entry["ahead_m"] != 100 or entry["listed_kph"] != int(row["제한속도"]):
            raise ValueError("unexpected distance or limit")
        fix["road"] = "_없는도로_"
        if idx.lookup(fix)["status"] == "reference_only":
          raise ValueError("wrong road accepted")
  finally:
    idx.db.close()
  return dict(counts), len(regions), sorted(all_regions-regions)


if __name__ == "__main__":
  print(replay(Path(sys.argv[1])))
