"""Summarise numeric USB events only. Never emit untrusted text or navigation destinations."""
import argparse
import datetime as dt
import json
import re
from collections import Counter
from pathlib import Path
from observe import KINDS, SPECIAL, AA_FIELDS, FIELDS

KST = dt.timezone(dt.timedelta(hours=9))
STATUS = {"start":{"version"}, "heartbeat":{"active"}, "stop":{"reason"}}


def analyze(path):
  path=Path(path)
  stamp=re.fullmatch(r"K5-nav-([0-9]{13})\.txt", path.name)
  if not stamp or path.is_symlink() or path.stat().st_size>4100000:
    raise ValueError("invalid log name or size")
  base=dt.datetime.fromtimestamp(int(stamp[1])/1000,KST)
  counts=Counter()
  last=None
  gap=0
  stopped=None
  distance=set()
  aa_d=0
  invalid=0
  with path.open("rb") as f:
    if f.readline(100).strip()!=b"elapsed_ms kind raw_fields":
      raise ValueError("unknown header")
    for row in f:
      if len(row)>512:
        invalid+=1
        continue
      try:
        elapsed,kind,*args=row.decode("ascii").split()
        t=int(elapsed)
        if not 0<=t<=1810000 or t<(last or 0) or stopped is not None:
          raise ValueError()
        if kind not in KINDS and kind not in STATUS:
          raise ValueError()
        allow=STATUS.get(kind,SPECIAL.get(kind,AA_FIELDS if kind=="aa" else FIELDS))
        data={}
        for item in args:
          k,v=item.split("=")
          if k not in allow or k in data or not re.fullmatch(r"-?[0-9]{1,6}",v):
            raise ValueError()
          data[k]=int(v)
        if kind in STATUS and set(data)!=allow:
          raise ValueError()
        if kind=="cluster_turn" and set(data)!=allow:
          raise ValueError()
        if kind=="scc_raw" and data.get("navivalidity")!=1:
          raise ValueError()
        if kind=="scc_invalid" and (set(data)!=allow or data["navivalidity"]==1):
          raise ValueError()
      except ValueError:
        invalid+=1
        continue
      gap=max(gap,t-(last or 0))
      last=t
      counts[kind]+=1
      if kind=="stop":
        stopped={1:"timer",2:"size",3:"input_closed"}.get(data["reason"],"unknown")
      elif kind=="cluster_turn":
        distance.add((data["display_milli"],data["unit_code"]))
      elif kind=="aa" and "aa_d" in data:
        aa_d+=1
  return dict(start_kst=base.isoformat(timespec="milliseconds"),
              last_kst=(base+dt.timedelta(milliseconds=last)).isoformat(timespec="milliseconds") if last is not None else None,
              last_ms=last,counts=dict(counts),largest_gap_ms=gap,malformed=invalid,
              distinct_turn_values=len(distance),aa_distance_candidates=aa_d,
              end=stopped or ("empty" if last is None else "unconfirmed"))


if __name__=="__main__":
  parser=argparse.ArgumentParser()
  parser.add_argument("folder",type=Path)
  args=parser.parse_args()
  for path in sorted(args.folder.glob("K5-nav-*.txt")):
    try:
      print(json.dumps(analyze(path),sort_keys=True))
    except (ValueError,OSError):
      print('{"error":"invalid or unreadable log"}')
