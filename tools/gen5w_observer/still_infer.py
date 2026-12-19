"""Independent still-image inference. No labels or prior scene in model state."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sys
import cv2
import numpy as np
from io_bridge import Bridge
from video_compare import views, MODELS
from project_paths import paths

LINEAR="2f43ea7e39d48bd017bfe229537b0962ad24b468961d258764dfaa1adac5da18"


def still(model,x):
  model.reset()
  if model.old:
    for key,view in zip(("input_imgs","big_input_imgs"),x):
      model.state[key][0,6:]=view
  else:
    model.state["state_img_q"][:]=x[:,None]
  p=model.step(x)
  return np.r_[p,*(line[:,1] for line in paths(model.last,model.old)[:2])]


def image(path):
  a=cv2.imread(str(path))
  h,w=a.shape[:2]
  top=(h-w//2)//2
  if top<0: raise ValueError("aspect")
  im=cv2.resize(a[top:top+w//2],(1024,512))
  return views(cv2.cvtColor(im,cv2.COLOR_BGR2YUV_I420))


def run(lab,name,n):
  root=lab/"minilab"
  MODELS["linear8.onnx"]=LINEAR
  models=[Bridge(Path(__file__).resolve().parents[2]/"selfdrive/modeld/models/supercombo.onnx",True),
          Bridge(lab/"latest.onnx",False),Bridge(root/"linear8.onnx",False)]
  files=sorted((root/name).glob("*.jpg"),key=lambda f:hashlib.sha256(f.name.encode()).digest())[:n]
  if len(files)!=n:raise ValueError("sample size")
  cv2.setNumThreads(1)
  rows=[]
  with ThreadPoolExecutor(3) as pool:
    for i,f in enumerate(files,1):
      x=image(f)
      rows.append(list(pool.map(still,models,[x]*3)))
      if i%250==0:print(name,i,flush=True)
  np.savez(root/(name+".npz"),ids=[f.stem for f in files],pred=np.stack(rows))


if __name__=="__main__":
  run(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
