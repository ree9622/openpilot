"""Offline centre scoring. A detected light is not a right-of-way decision."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
import onnxruntime as ort
from light_train import labels


def session(path):
  opts=ort.SessionOptions()
  opts.intra_op_num_threads=3
  return ort.InferenceSession(str(path),opts,providers=["CPUExecutionProvider"])


def signals(model,im,threshold=.45):
  if im.shape!=(384,640,3):raise ValueError("signal frame")
  raw=model.run(None,{"bgr":im.transpose(2,0,1)[None].astype(np.float32)/255})[0][0]
  if raw.shape!=(4,96,160) or not np.isfinite(raw).all():raise ValueError("signal grid")
  score=1/(1+np.exp(-np.clip(raw,-50,50)))
  peak=score.max(0)
  ys,xs=np.where((peak>=threshold)&(peak==cv2.dilate(peak,np.ones((3,3),np.uint8))))
  return sorted([(int(score[:,y,x].argmax())+1,int(x*4+2),int(y*4+2),float(peak[y,x]))
                 for y,x in zip(ys,xs)],key=lambda d:-d[3])


def match(truth,dets):
  counts=np.zeros((4,3),int)
  remaining=list(truth)
  for k,x,y,_ in dets:
    candidates=[(np.hypot(x-a,y-b),i) for i,(c,a,b,w,h) in enumerate(remaining)
                if k==c and abs(x-a)<=max(w/2,4) and abs(y-b)<=max(h/2,4)]
    if candidates:
      remaining.pop(min(candidates)[1])
      counts[k-1,0]+=1
    else: counts[k-1,1]+=1
  for k,*_ in remaining: counts[k-1,2]+=1
  return counts


def validate(q):
  model=session(q/"aux/signals.onnx")
  counts=np.zeros((4,3),int)
  filtered=counts.copy()
  files=sorted((q/"c_l2").glob("*.jpg"))
  for i,p in enumerate(files,1):
    dets=signals(model,cv2.imread(str(p)))
    truth=labels(p)
    counts+=match(truth,dets)
    filtered+=match(truth,[d for d in dets if d[3]>=.62 and 32<=d[2]<=238])
    if i%1000==0:print(i,flush=True)
  print(counts,counts.sum(0))
  (q/"aux/filtered.json").write_text(json.dumps(filtered.tolist()))
  (q/"aux/signal.json").write_text(json.dumps(dict(images=len(files),tp_fp_fn=counts.tolist()),indent=2))


if __name__=="__main__":
  validate(Path(sys.argv[1]))
