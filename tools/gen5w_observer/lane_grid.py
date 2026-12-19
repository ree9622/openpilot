"""Estimate undocumented row anchors using a disjoint image subset only."""
import hashlib
import json
from pathlib import Path
import sys
import cv2
import numpy as np


def calibrate(folder):
  files=sorted(folder.glob("*.jpg"),key=lambda f:hashlib.sha256(f.name.encode()).digest())[3000:3500]
  totals=np.zeros((72,384))
  counts=np.zeros(72)
  for f in files:
    a=cv2.imread(str(f),0).astype(float)
    for l in json.loads(f.with_suffix(".json").read_text())["all_lanes"]:
      for i,x in enumerate(l["norm_x"]):
        j=round(640*x)
        if 15<=j<625:
          totals[i]+=a[:,j]-(a[:,j-12]+a[:,j+12])/2
          counts[i]+=1
  ids=np.arange(32,57)
  y=np.argmax(totals[ids],axis=1)
  return np.polyfit(ids,y,1).tolist(),y.tolist()


if __name__=="__main__":
  print(calibrate(Path(sys.argv[1])))
