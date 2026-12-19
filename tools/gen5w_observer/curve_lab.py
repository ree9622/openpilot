"""Artificial road segments. Not a vehicle speed controller."""
import json
import math
from pathlib import Path
from camera_sim import simulate


def scenarios():
  runs=[]
  for road, speed, radii in (("국도",80,(80,140,220)),("고속도로",110,(220,320,450))):
    for radius in radii:
      target=3.6*math.sqrt(radius*1.6)
      for distance in (100,200,400):
        for lag in (1,2):
          s=simulate(speed,target,distance,lag)
          s.update(road=road,radius=radius,lateral=round((s["at"]/3.6)**2/radius,3))
          runs.append(s)
  return runs


def generate(folder):
  source=Path(__file__).with_name("curve_lab.html").read_text(encoding="utf-8-sig")
  data=scenarios()
  (folder/"CURVE.html").write_text(source.replace("__DATA__",json.dumps(data)),encoding="utf8")
  return data


if __name__=="__main__":
  import sys
  from collections import Counter
  runs=generate(Path(sys.argv[1]))
  for name in ("국도","고속도로"):
    print(name,Counter(r["state"] for r in runs if r["road"]==name))
