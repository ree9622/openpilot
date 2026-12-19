"""Original footage excerpts plus model estimates, no control interfaces."""
import sys
import subprocess
from pathlib import Path
import numpy as np
import cv2
from PIL import Image,ImageDraw
from render_compare import font, CREDITS, LABELS
from video_samples import CASES
from project_paths import paths, project, CAMERAS
from io_bridge import decode

W,H=1600,900
COLORS=[(61,207,255),(255,173,56)]
WHITE="#f0f7ff"
MUTE="#b4c8db"


def frame(rgb, raw, i, n):
  name,start=CASES[n]
  img=rgb.copy()
  probs=[]
  for j,key in enumerate(("c2","latest")):
    row=raw[key][i]
    p=decode(row,j==0)
    probs.append(p)
    for k,points in enumerate(paths(row,j==0)):
      uv=project(points,CAMERAS[name],W,H)
      if len(uv)<2: continue
      length=np.r_[0,np.cumsum(np.linalg.norm(np.diff(uv,axis=0),axis=1))]
      if not 0<length[-1]<5000: continue
      curve=np.array([np.interp(np.arange(0,length[-1],2),length,v) for v in uv.T]).T.round().astype("int32")
      mask=(np.arange(len(curve))+(j*9))%18<9
      if k==2:
        mask[:]=True
      layer=img.copy()
      for piece in np.split(curve,np.where(np.diff(mask))[0]+1):
        if len(piece)<2:continue
        if k!=2 and not mask[np.argmin(((curve-piece[0])**2).sum(1))]:continue
        cv2.polylines(layer,[piece],False,(5,17,28),(14 if j==0 else 8) if k==2 else 7,cv2.LINE_AA)
        cv2.polylines(layer,[piece],False,COLORS[j],(10 if j==0 else 5) if k==2 else 4,cv2.LINE_AA)
      alpha=.88 if k==2 else .42+.56*p[k+1]
      cv2.addWeighted(layer,alpha,img,1-alpha,0,dst=img)
  canvas=Image.fromarray(img)
  d=ImageDraw.Draw(canvas,"RGBA")
  def text(x,y,t,size=22,color=WHITE,bold=False,anchor="lm"):
    d.text((x,y),t,fill=color,font=font(size,bold),anchor=anchor)
  d.rectangle((0,0,W,94),fill=(5,15,28,237))
  text(38,44,"차선과 예상 경로",33,WHITE,True)
  for j,t in enumerate(["기존 콤마 2","최신 원본"]):
    x=390+235*j
    d.line((x,47,x+47,47),fill=COLORS[j],width=7)
    text(x+62,45,t,23,COLORS[j],True)
  text(1556,45,f"0{n+1} / 05     {LABELS[n]}    {start+i/20:.2f}초",23,WHITE,True,"rm")
  d.rounded_rectangle((32,124,440,294),18,fill=(5,15,28,208))
  text(53,156,"차선 확률",20,MUTE,True)
  for j,t in enumerate(["왼쪽","오른쪽"]):
    text(244+j*126,156,t,20,MUTE,False,"mm")
  for j,t in enumerate(["기존","최신"]):
    y=210+j*48
    text(54,y,t,22,COLORS[j],True)
    for k in range(2):
      text(244+126*k,y,f"{probs[j][k+1]*100:.0f}%",25,COLORS[j],True,"mm")
  d.rectangle((0,794,W,900),fill=(5,15,28,238))
  text(36,824,"점선은 양쪽 차선  ·  실선은 예상 주행 경로",23,WHITE,True)
  text(36,865,"단일 영상과 평면 도로를 가정한 근사 투영입니다. 낮은 확률의 차선은 흐리게 표시합니다.",18,MUTE)
  text(1558,825,f"{(n*128+i)/20:.2f}  /  32.00초",20,WHITE,True,"rm")
  text(1558,864,CREDITS[n],16,MUTE,False,"rm")
  d.rectangle((0,895,int(W*(n*128+i+1)/640),899),fill=COLORS[0])
  return canvas


def render(root,dest):
  with subprocess.Popen(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s","1600x900",
       "-r","20","-i","-","-an","-c:v","h264_nvenc","-cq","16","-preset","p5","-pix_fmt","yuv420p",
       "-movflags","+faststart",str(dest)],stdin=subprocess.PIPE) as enc:
    for n,(name,start) in enumerate(CASES):
      with np.load(root/(name+str(start)+".npz")) as data:
        raw={k:data[k] for k in ("c2","latest")}
      with subprocess.Popen(["ffmpeg","-v","error","-i",str(root/name),"-ss",str(start),"-vf",
              "fps=20,scale=1600:900","-frames:v","128","-pix_fmt","rgb24","-f","rawvideo","-"],stdout=subprocess.PIPE) as dec:
        for i in range(128):
          rgb=np.frombuffer(dec.stdout.read(W*H*3),np.uint8).reshape(H,W,3)
          enc.stdin.write(frame(rgb,raw,i,n).tobytes())
        if dec.wait():raise RuntimeError(name)
    enc.stdin.close()
    if enc.wait():raise RuntimeError("encode")


if __name__=="__main__":
  render(Path(sys.argv[1]),Path(sys.argv[2]))
