"""Desktop: stage public data, validate, atomically select a local generation."""
import csv
import datetime
import hashlib
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re

import sqlite3
import sys
import tempfile
import urllib.request as http
import zipfile

from camera_download import download

BASE = Path(__file__).resolve().parent
ITS = "https://www.its.go.kr"
PAGE = ITS+"/nodelink/nodelinkRef"
sys.path.insert(0, str(BASE/"geo"))


def digest(path):
  h = hashlib.sha256()
  with path.open("rb") as f:
    for block in iter(lambda:f.read(1024*1024), b""):
      h.update(block)
  return h.hexdigest()


def road_source():
  client = http.build_opener(http.HTTPCookieProcessor(CookieJar()))
  with client.open(PAGE,timeout=25) as resp:
    html = resp.read().decode("utf8")
  csrf = re.search(r'name="_csrf" content="([^"]+)"',html)[1]
  today = datetime.date.today()
  body = dict(searchType=-1,workingDirectory="/nodeLink",startDate=str(today-datetime.timedelta(days=365)),
              endDate=str(today))
  req = http.Request(ITS+"/opendata/getNodeLinkDataFileList",
                     data=json.dumps({"body":{"data":body}}).encode(),
                     headers={"Content-Type":"application/json","X-XSRF-TOKEN":csrf,
                              "X-Requested-With":"XMLHttpRequest","Referer":PAGE})
  with client.open(req,timeout=25) as resp:
    rows=json.load(resp)["body"]["data"]["fileVOList"]
  options=[]
  for row in rows:
    match=re.fullmatch(r"\[(\d{4}-\d\d-\d\d)\]NODELINKDATA",row["nodeOrginlFileNm"])
    key=row["atchFileId"]+"/"+row["nodeFileSeq"]
    if match and match[1]<=str(today) and re.fullmatch(r"DF_\d+/\d+",key):
      options.append((match[1],key))
  return max(options)


def roads(folder, key):
  url=ITS+"/opendata/nodelinkFileSDownload/"+key
  archive=folder/"roads.zip"
  with http.urlopen(http.Request(url,headers={"Referer":PAGE}),timeout=150) as src, archive.open("xb") as dest:
    for block in iter(lambda:src.read(1024*1024),b""):
      if dest.tell()>600*1024**2:
        raise ValueError("archive too large")
      dest.write(block)
  return archive


def extract(archive, folder):
  with zipfile.ZipFile(archive) as z:
    for layer in ("MOCT_LINK","MOCT_NODE"):
      for ext in ("prj","shp","shx","dbf"):
        name=layer+"."+ext
        if z.getinfo(name).file_size>800*1024**2:
          raise ValueError("layer too large")
        z.extract(name,folder)
      from pyproj import CRS
      crs=CRS.from_wkt((folder/(layer+".prj")).read_text())
      if digest(folder/(layer+".prj")) != "1c8a54c46851660d21b9e0a4c5a23cf506369ef7856c786d39319910906986f5" and crs.to_epsg() != 5186 and not crs.equals(CRS.from_epsg(5186),ignore_axis_order=True):
        raise ValueError("unexpected coordinate reference system")


def current(base):
  meta=json.loads((base/"catalog.json").read_text(encoding="utf8"))
  if not re.fullmatch("[0-9a-f]{64}",meta["sha"]):
    raise ValueError("invalid catalogue")
  path = base/("catalog-"+meta["sha"]+".db" if meta.get("updated") else "field.db")
  if digest(path)!=meta["sha"]:
    raise ValueError("catalogue digest mismatch")
  return meta,path


def diff(old, new):
  db=sqlite3.connect(new.resolve().as_uri()+"?mode=ro",uri=True)
  try:
    if db.execute("pragma integrity_check").fetchone()!=("ok",) or db.execute("pragma user_version").fetchone()!=(2,):
      raise ValueError("invalid index")
    db.execute("attach database ? as prev",(old.resolve().as_uri()+"?mode=ro",))
    cols="lat,lon,road,dir,level,kind,section,lim,heading,evidence,layers"
    def changes(a,b):
      return db.execute("select count(*) from (select "+cols+" from "+a+".cameras except select "+cols+" from "+b+".cameras)").fetchone()[0]
    added,removed=changes("main","prev"),changes("prev","main")
    count,matched,headed=db.execute("select count(*),count(layers),count(heading) from cameras").fetchone()
    if count<35000 or matched<count*.75 or headed<1000 or removed>count*.35:
      raise ValueError("coverage or change outside limits")
    return dict(indexed=count,added_or_changed=added,removed_or_changed=removed)
  finally:
    db.close()


def refresh(base=BASE, archive=None):
  old, path=current(base)
  date,key=road_source()
  if date<old["road_date"]:
    raise ValueError("older road edition")
  with tempfile.TemporaryDirectory(dir=str(base)) as tmp:
    folder=Path(tmp)
    csv_path=folder/"national.csv"
    total=download(csv_path)
    sha=digest(csv_path)
    if (date,key,sha)==(old["road_date"],old["road_key"],old["camera_sha"]):
      return {"changed":False,"rows":total,"road_date":date}
    with csv_path.open(encoding="utf-8-sig",newline="") as f:
      rows=list(csv.DictReader(f))
    if total<40000 or len({r["시도명"] for r in rows})<16 or max(r["데이터기준일자"] for r in rows)<old["camera_date"]:
      raise ValueError("incomplete or older camera release")
    if archive is not None and (date,key)==(old["road_date"],old["road_key"]):
      if digest(archive)!=old["road_sha"]:
        raise ValueError("cache mismatch")
    else:
      archive=roads(folder,key)
    extract(archive,folder)
    from road_join import prepare
    from road_direction import enrich
    prepare(folder)
    new=folder/"new.db"
    enrich(folder,new)
    changes=diff(path,new)
    version=digest(new)
    manifest=dict(updated=True,road_key=key,road_date=date,camera_sha=sha,road_sha=digest(archive),
                  camera_date=max(r["데이터기준일자"] for r in rows),sha=version,changes=changes)
    dest=base/("catalog-"+version+".db")
    if dest.exists() and digest(dest)!=version:
      raise ValueError("conflicting generation")
    if not dest.exists():
      os.replace(new,dest)
    for filename,obj in (("previous.json",old),("catalog.json",manifest)):
      temp=folder/filename
      temp.write_text(json.dumps(obj,sort_keys=True),encoding="utf8")
      os.replace(temp,base/filename)
    return dict(changed=True,road_date=date,**changes)


if __name__=="__main__":
  print(json.dumps(refresh(),sort_keys=True))
