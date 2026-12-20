"""Offline evidence only. Nearby intersections never establish travel direction."""
import csv
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import shapely as sh
import shapely.geometry
from pyproj import Transformer
from direction_review import labels,run
from road_join import clean


def aliases(name):
  names={name}
  if len(name)>=3 and name[-1] in "시군구읍면동":
    names.add(name[:-1])
  return names


def assess(place,areas,junctions,old,result):
  pair=labels(place)
  if not pair or result in ("양방향·코드 보류","설명 중복 보류") or "램프" in place or "진출" in place:
    return "유지",""
  votes=set()
  detail=[]
  for side,words in enumerate(pair):
    for word in sorted(words):
      if len(word)<2:
        continue
      for name,values in (("행정",areas),("교차로",junctions)):
        hits=[i for i,s in enumerate(values) if word in s]
        if len(hits)!=1:
          continue
        sign=1 if side==hits[0] else -1
        detail.append(name+" "+word+(" 일치" if sign==1 else " 반대"))
        votes.add((sign,name))
  signs={s for s,_ in votes}
  text=" / ".join(detail)
  if len(signs)>1 or (1 in signs and "반대" in result) or (-1 in signs and "일치" in result):
    return "상충 재검토",text
  if old!="보류" or not signs:
    return "유지",text
  if not all(areas) or "단서 상충" in result:
    return "경로 부족",text
  if not any(kind=="행정" for _,kind in votes):
    return "인접 교차로만",text
  return ("추가 정방향 단서" if 1 in signs else "추가 역방향 단서"),text


def main(root,out):
  features=json.loads((out/"admin.json").read_text(encoding="utf-8-sig"))["features"]
  areas=sh.STRtree([sh.geometry.shape(f["geometry"]) for f in features])
  names=[f["properties"]["adm_nm"] for f in features]
  inv=Transformer.from_crs(5186,4326,always_xy=True)
  def region(p):
    hits=areas.query(sh.Point(*inv.transform(p.x,p.y)),predicate="within")
    return names[hits[0]] if len(hits)==1 else ""
  db=sqlite3.connect((root/"join.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
  points=[(clean(n).upper(),sh.Point(x,y)) for n,x,y in db.execute("select name,x,y from nodes where name like '%거리' or name like '%교차로' or name like '%IC'")]
  tree=sh.STRtree([p for n,p in points])
  def side(path,here):
    regions=set()
    cross=set()
    for d,p in path:
      if 60<=d<=12000:
        if d>=250:
          regions.update(region(p).split()[1:])
        cross.update(points[i][0] for i in tree.query(p,predicate="dwithin",distance=80))
    words={word for n in regions for word in aliases(n)}
    words.difference_update(word for n in here.split() for word in aliases(n))
    return words,cross
  counts=Counter()
  with (out/"ADMIN.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["색인","도로","설치","행정구역","뒤 구역","앞 구역","뒤 교차로","앞 교차로","기존","단서","새 판정"])
    def record(cid,key,place,p,ahead,behind,old,result):
      here=region(p)
      a,x=side(behind,here)
      b,y=side(ahead,here)
      status,detail=assess(place,(a,b),(x,y),old,result) if here else ("경계 미확인","")
      counts[status]+=1
      w.writerow([cid,key,place,here,*[" · ".join(sorted(s)) for s in (a,b,x,y)],old,detail,status])
    run(root,root/"review20/CAMERAS.csv",out/"DIRECTIONS.csv",record)
  print(counts)


if __name__=="__main__":
  main(*map(Path,sys.argv[1:]))
