"""Offline matching of directed road geometry and fixed camera records."""
import csv
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np
from pyproj import Transformer
import shapely as sh
from camera_index import road_id
from camera_sim import simulate
from road_join import batches,clean,LEVEL

NAMES={"101":"고속국도","103":"일반국도"}


def delta(a,b):
  return abs((a-b+180)%360-180)


def bearing(g,d):
  a,b=g.interpolate(max(0,d-10)),g.interpolate(min(g.length,d+10))
  return math.degrees(math.atan2(b.x-a.x,b.y-a.y))%360


def curves(g,limit):
  # Detect runs of similarly oriented bends. Require a subsequent straight
  # sample to establish the exit; never declare a cut link end an exit.
  d=np.arange(0,g.length+.00001,20.)
  p=sh.line_interpolate_point(g,d)
  u=np.diff(sh.get_x(p)+1j*sh.get_y(p))
  a,b=u[:-1],u[1:]
  with np.errstate(invalid="ignore",divide="ignore"):
    k=2*(np.conj(a)*b).imag/(np.abs(a)*np.abs(b)*np.abs(a+b))
  valid=(np.minimum(abs(a),abs(b))>18)&np.isfinite(k)
  inside=valid&(abs(k)>=1/limit)&(abs(k)<=1/40)
  start=0
  for i in range(len(k)):
    if i and inside[i] and k[i]*k[i-1]<0:
      start=i
    if not inside[i]:
      if i-start>=3 and valid[i] and abs(k[i])<1/limit:
        values=abs(k[start:i])
        if any(max(t)<=2*min(t) for t in zip(values,values[1:],values[2:])):
          yield int(d[start+1]),int(d[i+1]),float(1/np.median(values))
      start=i+1


def previous(roads,incoming,link,position):
  path=[]
  traveled=0.
  while link not in path and len(path)<20:
    path.append(link)
    g,rank,name,level,node,_=roads[link]
    for begin,end,r in reversed(list(curves(g,800 if rank=="101" else 400))):
      if begin<=position<end:
        return
      if end<=position:
        dist=position-end+traveled
        if 0<dist<=300:
          return path,begin,end,r,dist
        return
    traveled+=position
    if traveled>=300:
      return
    candidates=[]
    for prev in incoming[node]:
      line,rank2,name2,level2,_,_=roads[prev]
      if (rank,name,level)==(rank2,name2,level2) and delta(bearing(line,line.length),bearing(g,0))<=30 and line.interpolate(line.length).distance(g.interpolate(0))<5:
        candidates.append(prev)
    if len(candidates)!=1:
      return
    link=candidates[0]
    position=roads[link][0].length


def analyze(folder,out):
  roads={}
  incoming=defaultdict(list)
  fields=["LINK_ID","F_NODE","T_NODE","ROAD_RANK","ROAD_TYPE","ROAD_NAME","LENGTH"]
  for geo,data in batches(folder/"MOCT_LINK.shp",fields):
    for i in np.flatnonzero(np.isin(data["ROAD_RANK"],list(NAMES))):
      link,f,t,rank,kind,name,length=[data[k][i] for k in fields]
      g=geo[i]
      if not name or not g or g.geom_type!="LineString" or not g.is_valid or g.length<=0 or abs(g.length-length)>.05*g.length:
        continue
      roads[link]=(g,rank,clean(name),LEVEL.get(kind),f,t)
      incoming[t].append(link)
  keys=list(roads)
  tree=sh.STRtree([roads[k][0] for k in keys])
  project=Transformer.from_crs(4326,5186,always_xy=True)
  db=sqlite3.connect((folder/"roads.db").resolve().as_uri()+"?mode=ro",uri=True)
  descriptions=defaultdict(list)
  with (folder/"national.csv").open(encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
      k=(float(r["위도"]),float(r["경도"]),int(r["도로노선방향"]),road_id(r["도로노선명"]))
      descriptions[k].append((r["데이터기준일자"],r["시군구명"],r["설치장소"]))
  nodes=sqlite3.connect((folder/"join.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
  counts=Counter()
  hits=[]
  examples=[]
  for cid,lat,lon,road,direction,level,heading,evidence,layers,limit in db.execute(
      "select rowid,lat,lon,road,dir,level,heading,evidence,layers,lim from cameras where kind like '%speed%' and section is null"):
    p=sh.Point(*project.transform(lon,lat))
    counts["고정식 과속 자료"]+=1
    if not level or layers!=level:
      counts["높이 불명 또는 혼재"]+=1
      continue
    matches=[]
    for j in tree.query(p,predicate="dwithin",distance=20):
      link=keys[j]
      g,rank,name,grade,_,_=roads[link]
      if road_id(name)!=road or grade!=level:
        continue
      at=g.project(p)
      if at<=0 or at>=g.length:
        continue
      if heading is not None and evidence and delta(heading,bearing(g,at))>25:
        continue
      matches.append((link,at))
    if not matches:
      counts["일치 도로 없음"]+=1
      continue
    strong=bool(heading is not None and evidence and direction in (1,2))
    if strong and len(matches)>1:
      counts["방향 일치 도로 중복"]+=1
      continue
    results=[]
    for link,at in matches:
      r=previous(roads,incoming,link,at)
      if r:
        results.append((r[-1],link,at,r))
    if not results:
      counts["직후 조건 밖 또는 경로 불명"]+=1
      continue
    dist,link,at,(path,begin,end,radius,_)=min(results)
    g,rank,name,grade,_,_=roads[link]
    label="방향 단서 일치" if strong else "방향 보류"
    counts[label]+=1
    hits.append([cid,label,NAMES[rank],name,path[-1],link,len(path)-1,round(radius,1),round(dist,1),limit,evidence or 0])
    if strong:
      date,region,place=max(descriptions[lat,lon,direction,road])
      for k in path:
        line,_,_,_,node1,node2=roads[k]
        for node,coord in [(node1,line.coords[0]),(node2,line.coords[-1])]:
          x,y=nodes.execute("select x,y from nodes where id=?",(node,)).fetchone()
          assert math.hypot(coord[0]-x,coord[1]-y)<5
      from shapely.ops import substring
      route=[]
      for k in reversed(path):
        line=roads[k][0]
        part=substring(line,max(0,begin-30) if k==path[-1] else 0,at if k==link else line.length)
        route.extend(part.coords)
      examples.append(dict(cid=cid,region=region,place=place,date=date,direction=direction,evidence=evidence,
                           road=name,kind=NAMES[rank],distance=round(dist,1),radius=round(radius,1),
                           turns=len(path)-1,lim=limit,points=np.round(route,2).tolist(),
                           bend=np.round(substring(roads[path[-1]][0],begin,end).coords,2).tolist()))
  nodes.close()
  db.close()
  for e in examples:
    e["conflict"]=any(e["cid"]!=f["cid"] and e["region"]==f["region"] and e["road"]==f["road"]
       and clean(e["place"])==clean(f["place"]) and math.dist(e["points"][-1],f["points"][-1])<=30 for f in examples)
    if e["conflict"]:
      counts["방향 단서 일치"]-=1
      counts["중복 의심"]+=1
      next(h for h in hits if h[0]==e["cid"])[1]="중복 의심"
      continue
    start=min(80 if e["kind"]=="일반국도" else 110,3.6*math.sqrt(e["radius"]*1.6))
    e["exit"]=round(start,2)
    if e["lim"] and 0<e["lim"]<start:
      s=simulate(start,e["lim"],e["distance"])
      e["result"]=s["state"]
      e["at"]=s["at"]
      e["required"]=s["required"]
    else:
      e["result"]="감속 조건 밖"

  assert counts["고정식 과속 자료"]*2==sum(counts.values())
  out.mkdir(exist_ok=True,parents=True)
  with (out/"CAMERAS.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["색인 행","방향 검토","구분","도로명","곡선 구간","카메라 구간","연결 횟수","추정 반지름(m)","출구 이후 거리(m)","기재 속도","방향 단서 수"])
    writer.writerows(sorted(hits,key=lambda x:(x[1],x[8])))
  (out/"examples.json").write_text(json.dumps(dict(counts=counts,examples=examples)),encoding="utf8")
  print(counts)


if __name__=="__main__":
  analyze(Path(sys.argv[1]),Path(sys.argv[2]))
