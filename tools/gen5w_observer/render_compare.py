"""Render the same time ranges used by video_samples.py, with no simulated boxes."""
from functools import lru_cache
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from video_samples import CASES

W,H = 1600,900
WHITE, MUTED, RULE = "#eff6ff", "#a2b5c8", "#2a4054"
COLORS = ("#71c3ff","#ffbc62")
LABELS = ["원주  ·  주간", "원주  ·  주간", "원주  ·  주간", "야간 도로", "도하  ·  야간 우천"]
CREDITS = ["원주시 도로주행  ·  CC0"]*3+["Bolide 9-22-24  /  WoodJesus  ·  CC BY 4.0",
                                    "Driving under rain  /  Muhammad Basheer  ·  CC BY 3.0"]


@lru_cache(None)
def font(size, bold):
  return ImageFont.truetype("C:/Windows/Fonts/malgun"+("bd" if bold else "")+".ttf", size)


def draw_frame(frame, data, n, i):
  canvas = Image.new("RGB",(W,H),"#091521")
  d = ImageDraw.Draw(canvas)
  def text(x,y,s,size=20,col=WHITE,bold=False,anchor="lm"):
    d.text((x,y),s,font=font(size,bold),fill=col,anchor=anchor)
  text(42,48,"주행 인식 비교",33,WHITE,True)
  text(318,50,"같은 장면에서 두 모델이 내놓은 확률",21,MUTED)
  text(1554,48,f"0{n+1}  /  05     {LABELS[n]}",25,WHITE,True,"rm")
  canvas.paste(frame,(40,98))
  d.rectangle((40,638,999,687),fill="#142739")
  text(56,662,f"원본 {CASES[n][1]+i/20:05.2f}초",19,WHITE,True)
  text(980,662,CREDITS[n],17,MUTED,False,"rm")
  d.rounded_rectangle((1024,98,1560,687),16,fill="#112334")
  for j,model in enumerate(("기존 콤마 2","최신 원본")):
    x=1050+j*248
    d.ellipse((x,130,x+14,144),fill=COLORS[j])
    text(x+24,136,model,23,COLORS[j],True)
  for k,(label,idx) in enumerate([("왼쪽 차선",1),("오른쪽 차선",2),("현재 선행차",4)]):
    y=202+k*159
    d.line((1050,y-28,1534,y-28),fill=RULE,width=1)
    text(1050,y,label,22,WHITE,True)
    for j,col in enumerate(COLORS):
      p=data[i,j,idx]
      yy=y+45+42*j
      d.rounded_rectangle((1050,yy-7,1425,yy+7),7,fill="#283f52")
      if p>.005:
        d.rounded_rectangle((1050,yy-7,1050+int(375*p),yy+7),6,fill=col)
      text(1532,yy,f"{p*100:.1f}%",23,col,True,"rm")
  text(1050,652,"높은 확률이 정확도를 보장하지 않습니다.",18,MUTED)
  text(42,741,"선행차 확률 변화",23,WHITE,True)
  text(42,780,"구간별 6.4초",18,MUTED)
  x0,x1=310,1555
  for j,p in enumerate((1,.5,0)):
    y=711+49*j
    d.line((x0,y,x1,y),fill=RULE)
    text(296,y,f"{int(p*100)}%",15,MUTED,False,"rm")
  cursor=x0+int((x1-x0)*i/127)
  d.line((cursor,705,cursor,815),fill=WHITE,width=1)
  for j,col in enumerate(COLORS):
    xy=[(x0+int((x1-x0)*t/127),809-int(v*98)) for t,v in enumerate(data[:,j,4])]
    d.line(xy,fill=("#365671","#755733")[j],width=2)
    if i: d.line(xy[:i+1],fill=col,width=4)
    x,y=xy[i]
    d.ellipse((x-5,y-5,x+5,y+5),fill=col)
  text(42,854,"단일 카메라로 두 시야를 근사한 재생 시험입니다. 차량 제어나 정답 판정에는 사용하지 않습니다.",18,MUTED)
  text(1555,854,f"{(n*128+i)/20:05.2f}  /  32.00초",19,WHITE,True,"rm")
  d.rectangle((0,894,int(W*(n*128+i+1)/640),899),fill=COLORS[0])
  return canvas


def render(root, target, codec="h264_nvenc"):
  opts = ["-cq","17","-preset","p5"] if codec=="h264_nvenc" else ["-crf","17","-preset","fast"]
  with subprocess.Popen(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s","1600x900",
       "-r","20","-i","-","-an","-c:v",codec,*opts,"-pix_fmt","yuv420p","-movflags","+faststart",str(target)],
       stdin=subprocess.PIPE) as enc:
    for n,(name,start) in enumerate(CASES):
      data=np.load(root/(name+str(start)+".npy"))
      with subprocess.Popen(["ffmpeg","-v","error","-i",str(root/name),"-ss",str(start),"-vf",
            "fps=20,scale=960:540","-frames:v","128","-pix_fmt","rgb24","-f","rawvideo","-"],stdout=subprocess.PIPE) as dec:
        for i in range(128):
          image=Image.frombytes("RGB",(960,540),dec.stdout.read(960*540*3))
          enc.stdin.write(draw_frame(image,data,n,i).tobytes())
        if dec.wait(): raise RuntimeError(name)
    enc.stdin.close()
    if enc.wait(): raise RuntimeError("encode")


if __name__=="__main__":
  render(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
