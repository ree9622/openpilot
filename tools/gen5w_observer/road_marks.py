"""Monocular candidates on a flat road, never a braking input."""
import cv2
import numpy as np


def distance(y,horizon=222,height=1.35,focal=352):
  if not all(np.isfinite([y,horizon,height,focal])) or height<=0 or focal<=0 or y<=horizon+10:
    return None
  return focal*height/(y-horizon)


def markings(image):
  if image.shape!=(384,640,3):raise ValueError("road view")
  grey=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
  a=grey[225:322,150:510]
  bright=cv2.morphologyEx(a,cv2.MORPH_TOPHAT,np.ones((13,1),np.uint8))
  mask=((bright>=22)&(a>=140)).astype(np.uint8)
  line=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((1,9),np.uint8))
  line=cv2.morphologyEx(line,cv2.MORPH_OPEN,np.ones((1,22),np.uint8))
  results=[]
  n,_,stats,_=cv2.connectedComponentsWithStats(line)
  for x,y,w,h,area in stats[1:]:
    if w>=130 and y+h>=32 and x<195 and x+w>165 and h<=16 and area>=w:
      results.append(("stop",int(x)+150,int(y+h)+225,int(w)))
  # Search for regular bright bars with darker gaps on at least two scanlines.
  rows=[]
  for j,row in enumerate(mask):
    edges=np.flatnonzero(np.diff(np.r_[0,row,0].astype(int))).reshape(-1,2)
    bars=[(a,b) for a,b in edges if 4<=b-a<=42]
    for i in range(len(bars)-4):
      group=bars[i:i+5]
      d=np.diff([.5*(a+b) for a,b in group])
      if min(d)>=7 and max(d)<=2*min(d) and group[-1][1]-group[0][0]>=55 and group[0][0]<200<group[-1][1]+50:
        rows.append((j,group[0][0],group[-1][1]))
        break
  for y,x,z in reversed(rows):
    if any(0<y-v<=3 and min(z,b)-max(x,a)>30 for v,a,b in rows):
      results.append(("cross",int(x)+150,int(y)+225,int(z-x)))
      break
  return results
