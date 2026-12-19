"""Offline scores on Korean validation annotations. Centre boxes are NOT ego-lane truth."""
import csv
import json
from pathlib import Path
import sys
import numpy as np
from project_paths import X

MODELS=("c2","latest","linear8")


def boundaries(lanes,idx=40):
  xs=[l["norm_x"][idx]*640 for l in lanes if l["valid"][idx] and 0<=l["norm_x"][idx]<=1]
  left=max((x for x in xs if x<320),default=None)
  right=min((x for x in xs if x>320),default=None)
  if left is not None and right is not None and 96<=right-left<=544:
    return np.array([left,right])


def centre(rows):
  return any(k==0 and .4<=x<=.6 and .025<=w<.65 and .15<=y<=.70 and y+h/2<.87
             for k,x,y,w,h in rows)


def score(root,name,fallback=False):
  data=np.load(root/(name+".npz"))
  pred=data["pred"]
  if pred.shape!=(len(data["ids"]),3,73) or not np.isfinite(pred).all():raise ValueError("shape")
  lane=name=="lane2"
  output=name+("-range" if fallback else "")
  values=[]
  with (root/(output+"-scores.csv")).open("w",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["id","row","left","right",*[m+s for m in MODELS for s in ("_left","_right")]] if lane else
                    ["id","centre_vehicle",*MODELS])
    for stem,p in zip(data["ids"],pred):
      base=root/name/str(stem)
      if lane:
        lanes=json.loads(base.with_suffix(".json").read_text())["all_lanes"]
        for idx in sorted(range(30,56),key=lambda k:abs(k-40)) if fallback else [40]:
          truth=boundaries(lanes,idx)
          if truth is not None:break
        if truth is None:continue
        dy=99+4*idx-384*.48
        x=640*.55*1.35/dy
        xy=np.array([320+dy*np.interp(x,X,line)/1.35 for line in p[:,7:].reshape(-1,33)]).reshape(3,2)
        values.append(abs(xy-truth))
        writer.writerow([stem,99+4*idx,*truth,*xy.ravel()])
      else:
        boxes=[list(map(float,s.split())) for s in base.with_suffix(".txt").read_text().splitlines() if s.strip()]
        truth=centre(boxes)
        values.append([truth,*p[:,4]])
        writer.writerow([stem,int(truth),*p[:,4]])
  a=np.array(values)
  stats=dict(images=len(pred),used=len(a))
  for i,m in enumerate(MODELS):
    if lane:
      err=a[:,i].flatten()
      stats[m]=dict(mae=err.mean(),median=np.median(err),within_32=(err<=32).mean())
    else:
      y=a[:,0]>0
      z=a[:,i+1]>=.5
      pos=a[y,i+1]
      neg=np.sort(a[~y,i+1])
      auc=(np.searchsorted(neg,pos,"left")+np.searchsorted(neg,pos,"right")).mean()/(2*len(neg)) if len(pos) and len(neg) else None
      stats[m]=dict(auc=auc,agreement=(z==y).mean(),tp=int((z&y).sum()),tn=int((~z&~y).sum()),
                    fp=int((z&~y).sum()),fn=int((~z&y).sum()))
  print(stats)
  (root/(output+"-summary.json")).write_text(json.dumps(stats,indent=2))


if __name__=="__main__":
  score(Path(sys.argv[1]),sys.argv[2])
  if sys.argv[2]=="lane2":score(Path(sys.argv[1]),"lane2",True)
