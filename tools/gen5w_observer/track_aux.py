"""File-only YOLOX tracking. A crossing is an image-space review candidate."""
import hashlib
from pathlib import Path
import sys
import json
import cv2
import numpy as np
from signal_eval import session

SHA="c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
# Manually inspected blue rider centres in clip10 at 2 Hz, 640 pixels wide.
RIDER={20:60,30:150,40:214,50:255,60:282,70:299,80:311,90:323,100:324,110:326}


def detect(net,im):
  a=np.full((640,640,3),114,np.float32)
  a[:384]=im[:,:,::-1]
  out=net.run(None,{net.get_inputs()[0].name:a.transpose(2,0,1)[None]})[0][0]
  boxes=[]
  start=0
  for stride in (8,16,32):
    n=640//stride
    part=out[start:start+n*n]
    start+=n*n
    for i in np.flatnonzero(part[:,4]>=.20):
      row=part[i]
      k=int(row[5:].argmax())
      p=float(row[4]*row[k+5])
      if k not in (2,3,5,7) or p<.20:continue
      x,y=(row[:2]+[i%n,i//n])*stride
      w,h=np.exp(row[2:4])*stride
      if y<384 and w>7 and h>7:
        boxes.append((k,float(x),float(y),float(w),float(h),p))
  keep=cv2.dnn.NMSBoxes([[x-w/2,y-h/2,w,h] for _,x,y,w,h,_ in boxes],[r[-1] for r in boxes],.20,.45)
  return [boxes[i] for i in np.asarray(keep).flatten()]


class Tracker:
  def __init__(self):
    self.live={}
    self.next_id=0

  def step(self,boxes):
    fresh={}
    for k,x,y,w,h,p in sorted(boxes,key=lambda r:-r[-1]):
      candidates=[]
      for i,t in self.live.items():
        if i in fresh or (t["k"]==3)!=(k==3):continue
        cost=np.hypot((x-t["x"]-t["vx"])/max(24,w),(y-t["y"])/max(24,h))
        if cost<.76 and .4<w/t["w"]<2.5:candidates.append((cost+.35*(t["age"]<3)+.1*t["gap"],i))
      if candidates:
        _,i=min(candidates)
        old=self.live[i]
        vx=.5*old["vx"]+.5*(x-old["x"])
        origin=old["origin"]
        age=old["age"]+1
      else:
        self.next_id+=1
        i=self.next_id
        vx=0
        origin=x
        age=1
      entry=age>=3 and abs(origin-320)>100 and abs(x-320)<72 and abs(x-origin)>90 and y+h/2>260 and h>=32
      fresh[i]=dict(k=k,x=x,y=y,w=w,h=h,p=p,vx=vx,origin=origin,age=age,gap=0,entry=bool(entry))
    for i,t in self.live.items():
      if i not in fresh and t["gap"]<3 and t["age"]>=3:
        fresh[i]=dict(t,gap=t["gap"]+1,x=t["x"]+t["vx"],entry=False)
    self.live=fresh
    return [dict(t,id=i) for i,t in fresh.items() if t["age"]>=3]


def run(folder):
  f=folder/"vehicles.onnx"
  if hashlib.sha256(f.read_bytes()).hexdigest()!=SHA:raise ValueError("weights")
  net=session(f)
  for s in (10,119):
    tracker=Tracker()
    rows=[]
    for im in np.load(folder/f"clip{s}.npy"):
      boxes=detect(net,im)
      rows.append(dict(boxes=boxes,tracks=tracker.step(boxes)))
    (folder/f"tracks{s}.json").write_text(json.dumps(rows))


if __name__=="__main__":
  run(Path(sys.argv[1]))
