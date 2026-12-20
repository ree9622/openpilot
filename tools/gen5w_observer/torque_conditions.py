"""Offline K5 command error by recorded speed and absolute desired curvature."""
import csv
import hashlib
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
from public_torque import SHA, controllers, read, replay

SPEED = ("54~70", "70~90", "90~110", "110 이상")
BEND = ("0~0.5", "0.5~1", "1~2", "2 이상")


def bucket(data, errors):
  speed = data[:,1]*3.6
  curvature = 1000*np.abs(data[:,5])/data[:,1]**2
  code = np.searchsorted([70,90,110],speed,side="right")*4 + np.searchsorted([.5,1,2],curvature,side="right")
  for k in np.unique(code):
    e = errors[code==k]
    yield int(k), (len(e), *e.sum(axis=0))


def summarize(entries):
  a = np.array(entries)
  n,base,learned = a.sum(axis=0)
  rng = np.random.default_rng(22)
  # Resample whole segment contributions and adjust for 16 comparisons.
  draws = []
  for _ in range(100):
    b = a[rng.integers(len(a),size=(200,len(a)))].sum(axis=1)
    draws.extend((b[:,2]-b[:,1])/b[:,0])
  low, high = np.quantile(draws,[.025/16,1-.025/16])
  wins = int(sum(a[:,2]<a[:,1]))
  if len(a)<30 or n<1000:
    verdict="자료 부족"
  elif high<0 and wins>len(a)/2:
    verdict="개선 후보"
  elif low>0:
    verdict="차이 증가"
  else:
    verdict="불확실"
  return [len(a),int(n),wins,base/n,learned/n,(learned-base)/n,low,high,verdict]


def main(src,out):
  if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA:
    raise ValueError("source mismatch")
  cls=controllers()
  groups=defaultdict(list)
  with zipfile.ZipFile(src) as z, (out/"PAIRS.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["구간","속도","곡률","표본","기본 차이 합","학습 차이 합"])
    for name in z.namelist():
      def collect(data, errors):
        for k,entry in bucket(data,errors):
          groups[k].append(entry)
          w.writerow([Path(name).stem,SPEED[k//4],BEND[k%4],*entry])
      with z.open(name) as stream:
        replay(cls,read(stream),collect)
  with (out/"CONDITIONS.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["속도(시속 킬로미터)","목표 곡률(킬로미터 역수)","구간","표본","개선 구간","기본","학습","변화","하한","상한","판정"])
    for k in range(16):
      w.writerow([SPEED[k//4],BEND[k%4]]+(summarize(groups[k]) if groups[k] else [0,0,0,"","","","","","자료 없음"]))


if __name__=="__main__":
  main(*map(Path,sys.argv[1:]))
