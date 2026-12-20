"""Deterministic, synthetic-only offline dashboard preview."""
import json
import math
import sys
from pathlib import Path
from drive_report import write_report


def generate(folder):
  file = folder/"example.jsonl"
  rows = []
  east = north = 0
  def wave(z):
    return .65*math.sin(z*2.2)+.25*math.sin(z*5.3)+.15*math.sin(z*7.1)
  for i in range(361):
    t = i/2
    heading = .12+.28*math.sin(t/19)+sum(a*(1+math.tanh((t-k)/2.8))/2 for k,a in
        ((28,1.3),(55,-1.5),(82,1.52),(117,1.1),(146,-1.38)))
    speed = 12+2*math.sin(t/6)-3.4*(math.tanh((t-42)/1.1)-math.tanh((t-49)/3))
    accel = math.cos(t/6)/3-3.4*(1/math.cosh((t-42)/1.1)**2/1.1-1/math.cosh((t-49)/3)**2/3)
    east += speed*.5*math.sin(heading) if i else 0
    north += speed*.5*math.cos(heading) if i else 0
    angle = 4*math.sin(t/5)+sum(a*math.exp(-((t-k)/3.5)**2) for k,a in ((28,52),(55,-49),(82,59),(117,45),(146,-36)))
    candidate = 40<=t<50 or 110<=t<115 or 145<=t<150
    gps = dict(status="unknown_road_or_direction",alignment="along",nearby_layers=["ground"],
               candidate_types=["speed"]) if candidate else dict(status="no_candidate")
    h = dict(wheel_deg=round(angle,1),speed_kph=round(speed*3.6,1),offset_deg=round(.5+.2*math.sin(t/6),2),
             mean_offset_deg=.43,learned_ratio=15.41,applied_ratio=15.4,cal_status=1,cal_percent=100,
             pitch_deg=.74,yaw_deg=.12,roll_deg=.03,cpu_c=round(50+t/12+2*math.sin(t/4),1),
             gpu_c=round(48+t/14,1),inference_ms=round(27+4*math.sin(t/3)+1.2*math.sin(t)+32*math.exp(-((t-111)/2)**2),2),
             lag_ms=round(-2+math.sin(t),2),drop_percent=.25,observer_ms=.42)
    if 0<=t<20:
      h.update(active=True,driver_steering=False,blinker=False,learned_valid=True,
               speed_kph=52,lane_cm=38 if t>=10 else 3,
               wheel_deg=round(3*math.sin(t*math.pi),2) if t<10 else 1)
    if i%20==0:
      h["free_gib"]=18.7
      h["free_percent"]=37
    if 70<=t<74:
      gps=dict(status="no_fix")
    row=dict(elapsed_ms=i*500,gps=gps,health=h)
    if gps["status"]!="no_fix":
      row["xy"]=[round(east),round(north)]
    row["tracking"]=[[j*50,3,wave(j/20),wave(j/20-.35)] for j in range(max(0,i*10-9),i*10+1)] if t>=90 else []
    if not i:
      row["steering"]=dict(base_ratio=15.5,max_ratio=17.5,live_ratio_enabled=1,angle_adjust_deg=.1,actuator_s=.36)
    h.update(assist_enabled=not 96<=t<102, set_kph=60 if t<42 else 50)
    if t==96:
      h["hint"]="buttonCancel"
    h.update(method=3,accel=round(accel,3),brake=False,gas=False)
    if t in (40,145):
      rows.append(dict(elapsed_ms=i*500,turn=dict(maneuver="left" if t==40 else "right")))
    if 15<=t<=20:
      row["slow"]=[]
      for k in range(5):
        ms=int(t*1000)+100*k
        d=(ms-15000)/1000
        row["slow"].append([ms,.65,.56,False,d>=4,False,True,False,8-.65*d,True,8-.65*d,0,True,0,
                            "pid",-.2,-.15,-.08,True,True])
    rows.append(row)
  rows.append({"summary":{"demo":True}})
  file.write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="ascii")
  return write_report(file,{"40":True,"45":True,"85":True,"110":False,"145":True,"155":False},demo=True)


if __name__=="__main__":
  generate(Path(sys.argv[1]))
