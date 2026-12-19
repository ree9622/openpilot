"""Extract sustained disagreements from paired offline replays."""
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw
from render_compare import font, CREDITS, COLORS
from video_samples import CASES
from io_bridge import decode


def windows(p):
  if p.ndim!=3 or p.shape[1:]!=(2,7) or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
    raise ValueError("probabilities")
  result=[]
  for k in (1,2,4):
    a,b=p[:,:,k].T
    delta=abs(a-b)
    indices=np.flatnonzero(((a>=.5)!=(b>=.5)) & (delta>=.3) & (np.arange(len(a))>=20))
    for run in np.split(indices,np.flatnonzero(np.diff(indices)>1)+1):
      if len(run)<5:continue
      peak=int(run[np.argmax(delta[run])])
      result.append(dict(field=k,first=int(run[0]),last=int(run[-1]),peak=peak,
                         gap=float(delta[peak]),old=float(a[peak]),latest=float(b[peak])))
  return sorted(result,key=lambda r:-r["gap"])


def encode(path):
  return subprocess.Popen(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s","1280x720",
      "-r","20","-i","-","-an","-c:v","h264_nvenc","-cq","18","-pix_fmt","yuv420p","-movflags","+faststart",str(path)],stdin=subprocess.PIPE)


def run(lab,target):
  events=[]
  clips=[]
  for n,(name,start) in enumerate(CASES):
    with np.load(lab/(name+str(start)+".npz")) as data:
      p=np.array([[decode(a,True),decode(b,False)] for a,b in zip(data["c2"],data["latest"])])
    if len(p)!=128: raise ValueError("incomplete")
    taken=[]
    for r in windows(p):
      i=max(0,min(88,r["peak"]-20))
      chosen=all(abs(i-j)>=40 for j in taken)
      events.append(dict(source=name,start=start,selected=chosen,**r))
      if chosen:
        clips.append((n,i,r["field"],p))
        taken.append(i)
  if not clips:raise ValueError("no disagreements")
  target.with_suffix(".json").write_text(json.dumps(events,indent=2))
  with encode(target) as enc:
    for idx,(n,i,k,p) in enumerate(clips):
      name,start=CASES[n]
      cmd=["ffmpeg","-v","error","-i",str(lab/name),"-ss",str(start+i/20),"-vf","fps=20,scale=1280:720",
           "-frames:v","40","-pix_fmt","rgb24","-f","rawvideo","-"]
      with subprocess.Popen(cmd,stdout=subprocess.PIPE) as dec:
        for j in range(i,i+40):
          im=Image.frombytes("RGB",(1280,720),dec.stdout.read(1280*720*3))
          d=ImageDraw.Draw(im,"RGBA")
          d.rectangle((0,0,1280,76),fill=(8,19,35,235))
          title={1:"왼쪽 차선",2:"오른쪽 차선",4:"선행차"}[k]
          d.text((32,18),f"{idx+1:02} / {len(clips):02}    판단 차이   ·   {title}",font=font(28,True))
          for h,label in enumerate(("기존","최신")):
            d.text((730+h*260,17),f"{label}   {p[j,h,k]:.1%}",font=font(29,True),fill=COLORS[h])
          d.rectangle((0,651,1280,720),fill=(8,19,35,235))
          d.text((30,670),f"원본 {start+j/20:.2f}초    ·    판정 기준 50%    ·    앞뒤 맥락 포함",font=font(19,False))
          d.text((1250,685),CREDITS[n],font=font(15,False),anchor="rm")
          enc.stdin.write(im.tobytes())
        if dec.wait():raise RuntimeError(name)
    enc.stdin.close()
    if enc.wait():raise RuntimeError("encode")
  print(len(events),len(clips))


if __name__=="__main__":
  run(Path(sys.argv[1]),Path(sys.argv[2]))
