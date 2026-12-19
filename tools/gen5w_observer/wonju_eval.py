"""Approximate near-lane pixel and lead presence evaluation. Labels never enter inference."""
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np

from io_bridge import Bridge
from project_paths import CAMERAS, lateral_at_row, paths
from weather_compare import CLIPS

HERE = Path(__file__).resolve().parent


def labels():
  with (HERE/"wonju_labels.csv").open(encoding="ascii") as stream:
    return {int(row["second"]):[int(row[k]) if row[k] else None for k in ("left_x","right_x","lead")]
            for row in csv.DictReader(stream)}


def evaluate(rows, model, threshold=.5):
  errors = []
  counts = dict(tp=0,fn=0,fp=0,tn=0)
  for row in rows:
    x,y,prob = row[model]
    left,right,lead = row["labels"]
    errors.extend(abs(a-b) for a,b in zip((x,y),(left,right)) if b is not None)
    if lead is not None:
      key = ("t" if (prob>=threshold)==bool(lead) else "f")+("p" if prob>=threshold else "n")
      counts[key] += 1
  return dict(points=len(errors),mae=float(np.mean(errors)),median=float(np.median(errors)),
              within20=sum(int(e<=20) for e in errors),**counts)


def samples(path):
  # Decode once. Keep the original time base even across omitted sections.
  cmd = ["ffmpeg","-v","error","-i",str(path),"-vf",
         "fps=20,crop=iw:iw/2,scale=1024:512","-pix_fmt","yuv420p","-f","rawvideo","-"]
  with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
    for i in range(10000):
      buf=proc.stdout.read(786432)
      if not buf: break
      if i%100==0 or i%100>=80:
        from video_compare import views
        yield i, views(buf)
    if proc.wait(): raise RuntimeError("decode")


def replay(root, extra=()):
  video=root/"korea.webm"
  if hashlib.sha256(video.read_bytes()).hexdigest()!=CLIPS[video.name][0]:
    raise ValueError("video")
  truth=labels()
  models=[Bridge(HERE.parents[1]/"selfdrive/modeld/models/supercombo.onnx",True),Bridge(root/"latest.onnx",False)]
  models.extend(Bridge(path,False) for path in extra)
  rows=[]
  with ThreadPoolExecutor(2) as pool:
    for i,image in samples(video):
      t=((i+99)//100)*5
      if t not in truth or not any(x is not None for x in truth[t]):continue
      if i%100==80:
        for model in models:model.reset()
      probs=list(pool.map(lambda m:m.step(image),models))
      if i%100:continue
      row=dict(second=t,labels=truth[t])
      for m,p,key in zip(models,probs,("c2","latest",*(p.stem for p in extra))):
        xy=paths(m.last,m.old)
        row[key]=[lateral_at_row(line,198,CAMERAS[video.name],480,270) for line in xy[:2]]+[float(p[4])]
      rows.append(row)
  if len(rows)!=sum(any(x is not None for x in v) for v in truth.values()):
    raise ValueError("incomplete")
  return rows


if __name__=="__main__":
  rows=replay(Path(sys.argv[1]))
  result={k:evaluate(rows,k) for k in ("c2","latest")}
  print(result)
  Path(sys.argv[2]).write_text(json.dumps(dict(summary=result,rows=rows),indent=2),encoding="utf8")
