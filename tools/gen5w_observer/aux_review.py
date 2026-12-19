"""Render offline signals, paint and object tracks. No control commands."""
from pathlib import Path
import json
import sys
import csv
import cv2
import numpy as np
from PIL import Image,ImageDraw
from render_compare import font,CREDITS
from scene_diff import encode
from signal_eval import session,signals
from road_marks import markings,distance
from track_aux import RIDER

NAMES=["","적색","황색","녹색","좌회전"]
COLORS=["","#ff7063","#ffce52","#5cf3b4","#8cdaff"]


def render(q):
  r=q/"aux"
  net=session(r/"signals.onnx")
  baseline=[float(z["lead0"]) for z in csv.DictReader((q/"Events.csv").read_text().splitlines()) if z["clip"].endswith("demo.mp4")]
  if len(baseline)!=120:raise ValueError("missing reference")
  log=[]
  with encode(r/"Review.mp4") as enc:
    for start in (65,85,119,13,10):
      frames=np.load(r/f"clip{start}.npy")
      tracks=json.loads((r/f"tracks{start}.json").read_text()) if start in (119,10) else None
      for i,image in enumerate(frames):
        canvas=Image.new("RGB",(1280,720),"#0b1726")
        canvas.paste(Image.fromarray(image[:,:,::-1]).resize((960,576)),(0,74))
        d=ImageDraw.Draw(canvas)
        def txt(x,y,t,size=20,c="#e8f2ff"):
          d.text((x,y),t,font=font(size,True),fill=c,anchor="lm")
        bike=start==10
        title="이륜차 진입 추적" if bike else "신호등과 도로 표시 후보"
        txt(25,37,title,28)
        txt(710,37,f"원본  {start+i/20:.2f}초",22)
        txt(988,37,"녹화 영상 시험",22,"#83d9ff")
        txt(25,685,"거리 미보정  ·  차량 제어 없음",20,"#ffbf68")
        credit="abhanedhjies / Vehicle-Cut-in-detection" if bike else CREDITS[4 if start==13 else 0]
        d.text((1250,685),credit,font=font(15,False),anchor="rm")
        lights=[] if bike else [b for b in signals(net,image,.62) if 32<=b[2]<=238]
        marks=[] if bike or start==13 else markings(image)
        obj=tracks[i]["tracks"] if tracks else []
        if not bike:
          txt(986,112,"신호등 후보",22)
          if not lights:txt(986,165,"검출 없음",22,"#9bacbf")
          for j,(k,x,y,p) in enumerate(lights[:4]):
            u,v=x*1.5,y*1.5+74
            d.ellipse((u-18,v-14,u+18,v+14),outline=COLORS[k],width=3)
            txt(986,165+42*j,f"{NAMES[k]}    {p:.0%}",23,COLORS[k])
          txt(986,375,"도로 표시 후보",22)
          if not marks:txt(986,425,"검출 없음",22,"#9bacbf")
          for j,(kind,x,y,w) in enumerate(marks):
            color="#ffbf68" if kind=="stop" else "#81e7ff"
            d.line((x*1.5,y*1.5+74,(x+w)*1.5,y*1.5+74),color,width=5)
            txt(986,425+42*j,("정지선" if kind=="stop" else "횡단보도")+f" 약 {distance(y):.1f} m",21,color)
        else:
          txt(986,112,"기존 선행차 확률",21)
          txt(986,168,f"{baseline[i]:.0%}",38,"#ffbf68")
          txt(986,300,"중앙 진입 후보",21)
          txt(986,354,"감지" if any(t["entry"] for t in obj) else "없음",30,"#83d9ff")
        for t in obj:
          if t["gap"] or (not bike and (abs(t["x"]-320)>80 or t["w"]<45)):continue
          if bike and t["k"]!=3:continue
          x,y,w,h=[t[k]*1.5 for k in ("x","y","w","h")]
          color="#ffbd56" if t["entry"] else "#69d6f8"
          top=y+74-h/2
          d.rectangle((max(0,x-w/2),top,min(959,x+w/2),min(649,y+74+h/2)),outline=color,width=3)
          txt(max(4,x-w/2),top-14,str(t["id"]),16,color)
        log.append(dict(start=start,i=i,lights=lights,marks=marks,entries=[t["id"] for t in obj if t["entry"]]))
        enc.stdin.write(canvas.tobytes())
    enc.stdin.close()
    if enc.wait():raise RuntimeError("render")
  (r/"review.json").write_text(json.dumps(log))
  samples=json.loads((r/"tracks10.json").read_text())
  for i,x in RIDER.items():
    matches=[t for t in samples[i]["tracks"] if t["k"]==3 and not t["gap"] and abs(t["x"]-x)<25 and t["y"]>245]
    print(i,baseline[i],[(t["id"],t["entry"]) for t in matches])


if __name__=="__main__":
  render(Path(sys.argv[1]))
