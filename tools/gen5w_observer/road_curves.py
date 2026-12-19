"""Desktop analysis of public directed links, never used by a vehicle process."""
import csv
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh

from road_join import batches
from camera_sim import simulate


def radii(geo):
  # Three consecutive signed Menger curvatures, spaced by 20 m.
  lengths=sh.length(geo)
  n=np.maximum(0,np.floor(lengths/20).astype(int)-3)
  ids=np.repeat(np.arange(len(geo)),n)
  if not len(ids):
    return []
  d=(np.arange(len(ids))-np.repeat(np.cumsum(n)-n,n))*20.
  def point(offset):
    q=sh.line_interpolate_point(geo[ids],d+offset)
    return sh.get_x(q)+1j*sh.get_y(q)
  points=[point(i*20) for i in range(5)]
  arms=np.diff(points,axis=0)
  a,b=arms[:-1],arms[1:]
  with np.errstate(invalid="ignore",divide="ignore"):
    k=2*(np.conj(a)*b).imag/(np.abs(a)*np.abs(b)*np.abs(a+b))
    lo=np.abs(k).min(axis=0)
    hi=np.abs(k).max(axis=0)
    good=((k>0).all(axis=0)|(k<0).all(axis=0))&(lo>0)&(hi<=2*lo)&(np.abs(arms).min(axis=0)>18)
    radius=1/np.median(np.abs(k),axis=0)
  valid=np.flatnonzero(good & (radius>=40) & (radius<=2000))
  best={}
  for i in valid:
    j=ids[i]
    if j not in best or radius[i]<best[j][0]:
      best[j]=(float(radius[i]),int(d[i]+40))
  return [(j,*v) for j,v in best.items()]


def generate(folder,out):
  counts=Counter()
  examples={}
  out.mkdir(exist_ok=True,parents=True)
  with (out/"CURVES.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["도로 등급","방향별 구간","시작점부터 거리(m)","반지름(m)","곡률(1/m)","가상 진입 속도(km/h)","가상 목표(km/h)","결과"])
    for geo,data in batches(folder/"MOCT_LINK.shp",["ROAD_RANK","LINK_ID","LENGTH"]):
      counts["all"]+=len(geo)
      for rank,name,speed in (("101","고속국도",110),("103","일반국도",80)):
        mask=data["ROAD_RANK"]==rank
        counts[name+" 전체"]+=int(mask.sum())
        g=geo[mask]
        length=sh.length(g)
        ok=(sh.get_type_id(g)==1)&sh.is_valid(g)&(length>=80)&(np.abs(length-data["LENGTH"][mask])<=length*.05)
        counts[name+" 분석"]+=int(ok.sum())
        links=data["LINK_ID"][mask][ok]
        g=g[ok]
        for j,r,offset in radii(g):
          counts[name+" 곡선"]+=1
          target=math.sqrt(1.6*r)*3.6
          if target>=speed:
            state="감속 조건 밖"
            entry=speed
          else:
            duration=1.5*(speed-target)/3.6/1.5
            need=speed/3.6+duration*(speed+target)/7.2
            if need<=200:
              state="여유 확보" if need<=170 else "여유 부족"
              entry=target
            else:
              state="미도달"
              entry=simulate(speed,target,200)["at"]
            key=name+" "+state
            if key not in examples:
              run=simulate(speed,target,200)
              assert run["state"]==state
              run.update(road=name,link=str(links[j]),radius=round(r,2),offset=offset,
                         xy=sh.get_coordinates(g[j]).round(1).tolist())
              examples[key]=run
          counts[name+" "+state]+=1
          w.writerow([name,links[j],offset,round(r,2),round(1/r,8),round(entry,2),round(target,2),state])
  result=dict(counts=dict(counts),examples=list(examples.values()))
  (out/"curves.json").write_text(json.dumps(result),encoding="utf8")
  render(out)
  print(json.dumps(dict(counts),ensure_ascii=False))


def render(out):
  page=Path(__file__).with_name('road_curves.html').read_text(encoding='utf-8-sig')
  data=(out/'curves.json').read_text(encoding='utf8')
  (out/'ROADS.html').write_text(page.replace('__DATA__',data),encoding='utf8')


if __name__=="__main__":
  import sys
  generate(Path(sys.argv[1]),Path(sys.argv[2]))
