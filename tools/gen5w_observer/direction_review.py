"""Secondary offline evidence for the 303 held curve/camera pairs."""
import csv
import math
from collections import Counter,defaultdict
from pathlib import Path
import re
import sqlite3
import sys

import numpy as np
from pyproj import Transformer
from shapely import Point
from curve_cameras import bearing,delta
from road_join import batches,clean
from camera_index import road_id


def labels(text):
  t=re.sub(r"[-=]+>|⇒|➜|▶","→",text)
  if "↔" in t or "양방향" in t or t.count("→")+t.count("←")>1:
    return None
  if "→" in t or "←" in t:
    a,b=re.split("[→←]",t)
    a=re.split(r"[（(\[\s]",a.strip())[-1]
    b=re.split(r"[）)\]\s]",b.strip())[0]
    if "←" in t:
      a,b=b,a
  else:
    match=re.search(r"([가-힣a-zA-Z0-9]{2,18})\s*(?:방면|방향)",t)
    if not match:
      return None
    a,b="",match[1]
  def parts(s):
    return {re.sub("(방면|방향)$","",v).upper() for v in re.split("[,/·]",s) if len(v)>=2}
  return parts(a),parts(b)


def matches(words,nodes):
  exact=set()
  aliases=set()
  for word in words:
    for name,distance in nodes:
      if not 60<=distance<=12000 or not name:
        continue
      if word==name and len(word)>=3:
        exact.add(name)
      elif name in {word+s for s in ("교차로","사거리","삼거리","IC","면사무소","읍사무소","시청","군청","면","읍","마을")}:
        aliases.add(name)
      elif word.endswith(("읍","면")) and name==word+"사무소":
        aliases.add(name)
  return exact,aliases


def decide(text,front,back,direction):
  if direction==3 or "양방향" in text or "↔" in text:
    return "양방향·코드 보류",""
  pair=labels(text)
  if not pair:
    return "방향 문구 부족",""
  votes=[]
  for words,right,wrong in ((pair[0],back,front),(pair[1],front,back)):
    for sign,nodes in [(1,right),(-1,wrong)]:
      exact,approx=matches(words,nodes)
      if exact or approx:
        votes.append((sign,bool(exact),"·".join(sorted(exact or approx))))
  detail=" / ".join(("일치 " if sign==1 else "반대 ")+s for sign,_,s in votes)
  signs={v[0] for v in votes}
  if len(signs)==2:
    return "단서 상충",detail
  if not votes:
    return "연결 지명 미확인",""
  if not any(exact for _,exact,_ in votes):
    return ("유사 지명 일치" if 1 in signs else "유사 지명 반대"),detail
  return ("연결 지명 일치" if 1 in signs else "반대 방향 단서"),detail


def run(root,source,out,observe=None):
  with source.open(encoding="utf-8-sig") as f:
    rows=[r for r in csv.DictReader(f) if r["방향 검토"]=="방향 보류"]
  assert len(rows)==len({r["색인 행"] for r in rows})==303
  wanted={r["도로명"] for r in rows}
  db=sqlite3.connect((root/"roads.db").resolve().as_uri()+"?mode=ro",uri=True)
  nodes=sqlite3.connect((root/"join.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
  raw=defaultdict(set)
  with (root/"national.csv").open(encoding="utf-8-sig") as f:
    for a in csv.DictReader(f):
      if clean(a["도로노선명"]) in wanted and "01" in [v.zfill(2) for v in a["단속구분"].split("+")] and not a["단속구간위치구분"].strip():
        raw[float(a["위도"]),float(a["경도"]),int(a["도로노선방향"]),clean(a["도로노선명"]),int(a["제한속도"]) or None].add(a["설치장소"])
  roads={}
  starts,ends=defaultdict(list),defaultdict(list)
  fields=["LINK_ID","F_NODE","T_NODE","ROAD_RANK","ROAD_NAME"]
  for geo,data in batches(root/"MOCT_LINK.shp",fields):
    for i in np.flatnonzero(np.isin(data["ROAD_RANK"],["101","103"])):
      link,f,t,rank,name=[data[k][i] for k in fields]
      if clean(name) not in wanted or geo[i].geom_type!="LineString":
        continue
      roads[link]=(geo[i],rank,clean(name),f,t)
      starts[f].append(link)
      ends[t].append(link)
  def follow(link,d,forward):
    seen=set()
    names=[]
    points=[]
    while link not in seen and d<=12000 and len(seen)<150:
      seen.add(link)
      g,rank,name,f,t=roads[link]
      node=t if forward else f
      row=nodes.execute("select name,x,y from nodes where id=?",(node,)).fetchone()
      endpoint=g.interpolate(g.length if forward else 0)
      if not row or endpoint.distance(Point(*row[1:]))>5:
        break
      points.append((d,endpoint))
      if row[0]:
        names.append((clean(row[0]).upper(),d))
      candidates=[]
      for k in (starts if forward else ends)[node]:
        h,r,n,_,_=roads[k]
        if (r,n)!=(rank,name) or h.interpolate(0 if forward else h.length).distance(endpoint)>5:
          continue
        if delta(bearing(g,g.length if forward else 0),bearing(h,0 if forward else h.length))<=50:
          candidates.append(k)
      if len(candidates)!=1:
        break
      link=candidates[0]
      d+=roads[link][0].length
    return names,points
  project=Transformer.from_crs(4326,5186,always_xy=True)
  counts=Counter()
  repeats=Counter((r["카메라 구간"],r["출구 이후 거리(m)"]) for r in rows)
  with out.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["색인 행","도로명","카메라 구간","출구 이후 거리","설치 설명","추가 판정","연결 지명","앞 지명 수","뒤 지명 수","최종 분류"])
    for row in rows:
      cid,key,link=row["색인 행"],row["도로명"],row["카메라 구간"]
      lat,lon,direction,road,limit=db.execute("select lat,lon,dir,road,lim from cameras where rowid=?",(cid,)).fetchone()
      g=roads[link][0]
      p=Point(*project.transform(lon,lat))
      assert road==road_id(key) and g.distance(p)<=20 and roads[link][2]==key
      at=g.project(p)
      (front,ahead),(back,behind)=follow(link,g.length-at,True),follow(link,at,False)
      desc=raw[lat,lon,direction,key,limit]
      assert desc
      place=" / ".join(sorted(desc))
      result,detail=decide(place,front,back,direction) if len(desc)==1 else ("설명 중복 보류","")
      if result=="연결 지명 일치":
        if repeats[link,row["출구 이후 거리(m)"]]>1 or "램프" in place or "진출" in place:
          status="중복 또는 램프 보류"
        elif detail.count("일치 ")==2:
          status="양쪽 지명 일치 후보"
        else:
          status="한쪽 지명 일치 후보"
      elif result=="반대 방향 단서":
        status="기존 방향 재검토"
      else:
        status="보류"
      if observe is not None:
        observe(cid,key,place,p,ahead,behind,status,result)
      counts[status]+=1
      w.writerow([cid,key,link,row["출구 이후 거리(m)"],place,result,detail,len(front),len(back),status])
  print(counts)


if __name__=="__main__":
  run(*map(Path,sys.argv[1:]))
