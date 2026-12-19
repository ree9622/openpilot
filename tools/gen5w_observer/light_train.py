"""Small signal centre detector. Train split only, colour and left arrow labels."""
from pathlib import Path
import hashlib
import sys
import numpy as np
import cv2


def labels(p):
  return [(int(k),x*640,y*384,w*640,h*384) for k,x,y,w,h in
          (map(float,line.split()) for line in p.with_suffix(".txt").read_text().splitlines() if line.strip()) if k>0]


def patches(q):
  rng=np.random.default_rng(87)
  inputs,targets=[],[]
  val={hashlib.sha256(p.read_bytes()).digest() for p in (q/"c_l2").glob("*.jpg")}
  cv2.setNumThreads(1)
  for p in sorted((q/"aux/train").glob("*.jpg")):
    if hashlib.sha256(p.read_bytes()).digest() in val: continue
    boxes=labels(p)
    a=cv2.imread(str(p))
    if a.shape!=(384,640,3):raise ValueError("shape")
    centres=[(x,y) for _,x,y,_,_ in boxes]
    centres.append((rng.integers(640),rng.integers(300)))
    for x,y in centres:
      u=int(np.clip(x-rng.integers(20,76),0,544))
      v=int(np.clip(y-rng.integers(16,48),0,320))
      grid=np.zeros((16,24),np.uint8)
      for k,b,c,_,_ in boxes:
        if u<=b<u+96 and v<=c<v+64:grid[int(c-v)//4,int(b-u)//4]=k
      inputs.append(a[v:v+64,u:u+96].copy())
      targets.append(grid)
  print("samples",len(inputs),flush=True)
  np.save(q/"aux/x.npy",np.stack(inputs))
  np.save(q/"aux/y.npy",np.stack(targets))


def train(q):
  import torch
  from torch import nn
  torch.manual_seed(87)
  torch.set_num_threads(3)
  dev="cuda" if torch.cuda.is_available() else "cpu"
  print(dev,flush=True)
  x=torch.from_numpy(np.load(q/"aux/x.npy")).to(dev)
  y=torch.from_numpy(np.load(q/"aux/y.npy")).to(dev)
  layers=[]
  for a,b,s in [(3,12,1),(12,16,2),(16,24,1),(24,24,2),(24,32,1),(32,40,1),(40,48,1)]:
    layers.extend([nn.Conv2d(a,b,3,s,1,bias=False),nn.BatchNorm2d(b),nn.ReLU()])
  net=nn.Sequential(*layers,nn.Conv2d(48,4,1)).to(dev,memory_format=torch.channels_last)
  nn.init.constant_(net[-1].bias,-4)
  opt=torch.optim.AdamW(net.parameters(),lr=.003)
  schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,10)
  classes=torch.arange(1,5,device=dev)[None,:,None,None]
  for epoch in range(10):
    total=torch.zeros((),device=dev)
    for idx in torch.randperm(len(x),device=dev).split(256):
      a=x[idx].permute(0,3,1,2).float()/255
      a=(a*(.82+.36*torch.rand((len(idx),1,1,1),device=dev))).clamp(0,1)
      gt=(y[idx,None]==classes).float()
      opt.zero_grad(set_to_none=True)
      with torch.autocast(dev,dtype=torch.bfloat16,enabled=dev=="cuda"):
        pred=net(a)
      p=pred.float().sigmoid()
      loss=(torch.nn.functional.binary_cross_entropy_with_logits(pred.float(),gt,reduction="none")*(p-gt).square()).sum()/len(idx)
      loss.backward()
      opt.step()
      total+=loss.detach()
    schedule.step()
    print(epoch,float(total.item()),flush=True)
  net.eval().cpu()
  torch.onnx.export(net,torch.rand(1,3,384,640),str(q/"aux/signals.onnx"),opset_version=17,dynamo=False,
                    input_names=["bgr"],output_names=["scores"])


if __name__=="__main__":
  folder=Path(sys.argv[1])
  if not (folder/"aux/y.npy").exists():patches(folder)
  train(folder)
