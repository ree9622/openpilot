"""Manual scene context and model traces. No signal, line or cut-in classifier."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw
from io_bridge import Bridge
from video_compare import frames
from weather_compare import CLIPS
from render_compare import font,CREDITS
from scene_diff import encode

SOURCES=[("rain.webm",13,9,"신호 변화","붉은 신호가 꺼진 뒤 앞차가 출발합니다.",CREDITS[4]),
         ("korea.webm",120,5,"교차로 통과","녹색 신호와 횡단보도 앞 흰 선의 위치를 확인하세요.",CREDITS[0]),
         ("minilab/demo.mp4",10,6,"이륜차 진입","왼쪽에서 이륜차가 들어와 앞쪽으로 이동합니다.","abhanedhjies / Vehicle-Cut-in-detection · demo video")]
DEMO="08610a3e24ea3d1cd07d719591424fefab5eb896881521937d8f3f6e1b1301f1"


def trace(raw,prob):
  if raw.shape!=(2580,) or not np.isfinite(raw).all():raise ValueError("modern output")
  plan=raw[917:1412].reshape(33,15)
  lead=raw[1907:1979].reshape(3,6,4)
  v=np.interp(2,10*(np.arange(33)/32)**2,plan[:,3])
  return [prob[4],prob[5],float(plan[0,3]),v,float(lead[0,0,0]),float(lead[0,0,1])]


def review(lab,dest):
  model=Bridge(lab/"latest.onnx",False)
  with encode(dest) as enc,dest.with_suffix(".csv").open("w",newline="") as log:
    writer=csv.writer(log)
    writer.writerow(["clip","source_s","lead0","lead2","v0_mps","v2_mps","lead_x","lead_y"])
    for n,(name,t,duration,title,note,credit) in enumerate(SOURCES):
      p=lab/name
      if hashlib.sha256(p.read_bytes()).hexdigest()!=(DEMO if n==2 else CLIPS[name][0]):raise ValueError(name)
      model.reset()
      rows=[]
      for i,x in enumerate(frames(p,20*(duration+1),t-1,native=True)):
        prob=model.step(x)
        if i>=20:rows.append(trace(model.last,prob))
      if len(rows)!=20*duration:raise ValueError("short source")
      cmd=["ffmpeg","-v","error","-i",str(p),"-ss",str(t),"-vf","fps=20,scale=960:540",
           "-frames:v",str(len(rows)),"-pix_fmt","rgb24","-f","rawvideo","-"]
      with subprocess.Popen(cmd,stdout=subprocess.PIPE) as dec:
        for i,r in enumerate(rows):
          writer.writerow([name,t+i/20,*r])
          im=Image.new("RGB",(1280,720),"#0b1826")
          im.paste(Image.frombytes("RGB",(960,540),dec.stdout.read(960*540*3)),(0,76))
          dr=ImageDraw.Draw(im)
          def txt(x,y,s,size=20,c="#ecf3fd"):
            dr.text((x,y),s,font=font(size,True),fill=c,anchor="lm")
          txt(25,37,f"0{n+1}   /   {title}     ·     원본 {t+i/20:.2f}초",27)
          txt(980,38,"최신 모델 출력",23,"#6ee1d7")
          for j,(label,value) in enumerate([("현재 선행차 확률",f"{r[0]:.0%}"),("2초 뒤 선행차 확률",f"{r[1]:.0%}"),
                                            ("현재 추정 속도",f"{3.6*r[2]:.1f} km/h"),("2초 뒤 계획 속도",f"{3.6*r[3]:.1f} km/h")]):
            y=122+j*127
            txt(985,y,label,20,"#a7bbcf")
            txt(985,y+48,value,32,"#ffbd69")
            if j<2:dr.rectangle((985,y+83,985+int(250*r[j]),y+88),fill="#ffbd69")
          txt(24,647,"영상 관찰   "+note,21)
          txt(24,690,"신호 색상·정지선·끼어들기 직접 판정 없음",18,"#ffbd69")
          dr.text((1250,690),credit,font=font(15,False),anchor="rm",fill="#aeccde")
          enc.stdin.write(im.tobytes())
        if dec.wait():raise RuntimeError(name)
    enc.stdin.close()
    if enc.wait():raise RuntimeError("encode")


if __name__=="__main__":
  review(Path(sys.argv[1]),Path(sys.argv[2]))
