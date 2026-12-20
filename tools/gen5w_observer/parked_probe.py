"""Read only selected numeric fields on an offroad C2. Stream over SSH stdin."""
import json
import math
from pathlib import Path
import re
import subprocess

PARAMS=Path("/data/params/d")
REPO=Path("/data/openpilot")
FLAGS=("UseRadarTrack","RadarDisable","StoppingDistAdj","E2ELong","CustomTREnabled","ShowStopLine")
CP_FLAGS=("openpilotLongitudinalControl","pcmCruise","radarOffCan","stoppingControl")
CP_NUM=("sccBus","vEgoStopping","vEgoStarting","stopAccel","stoppingDecelRate")


def raw(base,name,limit=16):
  try:
    with (base/name).open("rb") as stream:
      data=stream.read(limit+1)
    return data if 0<len(data)<=limit else None
  except OSError:
    return None


def flag(base,name):
  return {b"0":False,b"1":True}.get(raw(base,name))


def guard(base):
  if flag(base,"IsOnroad") is not False or flag(base,"IsOffroad") is not True:
    raise RuntimeError("offroad required")


def extract(obj):
  if getattr(obj,'carName','')!='hyundai':
    return {'unsupported':True}
  values={}
  for key in CP_FLAGS+CP_NUM:
    try:
      v=getattr(obj,key)
      if key in CP_FLAGS and type(v) is bool:
        values[key]=v
      if key in CP_NUM and type(v) in (float,int) and math.isfinite(v) and abs(v)<=100:
        values[key]=round(v,4)
    except Exception:
      pass
  return values


def decode(data,schema):
  if not data:
    return None
  if schema is None:
    return {"unreadable":True}
  try:
    msg=schema.CarParams.from_bytes(data)
    if hasattr(msg,"__enter__"):
      with msg as obj:
        return extract(obj)
    return extract(msg)
  except Exception:
    return {"unreadable":True}


def inspect(base,repo,schema):
  guard(base)
  settings={key:flag(base,key) for key in FLAGS}
  for k in ("StoppingDist","DynamicTRGap","CruiseGap1","CruiseGap2","CruiseGap3","CruiseGap4"):
    b=raw(base,k)
    if b and re.fullmatch(b"[0-9]{1,4}",b):
      settings[k]=int(b)
  cp={k:decode(raw(base,k,2097152),schema) for k in ("CarParams","CarParamsCache")}
  revision=None
  try:
    rev=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],stderr=subprocess.DEVNULL,timeout=3).decode().strip()
    if re.fullmatch("[0-9a-f]{40}",rev):
      revision=rev
  except Exception:
    pass
  guard(base)
  return dict(schema=1,revision=revision,settings=settings,**cp)


if __name__=="__main__":
  try:
    guard(PARAMS)
    try:
      import capnp
      car=capnp.load(str(REPO/"cereal/car.capnp"))
    except Exception:
      car=None
    print(json.dumps(inspect(PARAMS,REPO,car),allow_nan=False))
  except RuntimeError:
    print('{"error":"offroad"}')
