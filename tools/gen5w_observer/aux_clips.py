"""Fixed offline camera clips at 20 Hz. Source seconds, independent of model time."""
import hashlib
from pathlib import Path
import subprocess
import sys
import numpy as np
from weather_compare import CLIPS
from event_review import DEMO

CLIPS20={"korea.webm":[(65,69),(85,90),(119,125)],"rain.webm":[(13,20)],"minilab/demo.mp4":[(10,16)]}


def cache(lab):
  for name,cuts in CLIPS20.items():
    source=lab/name
    if hashlib.sha256(source.read_bytes()).hexdigest()!=(DEMO if name.endswith("mp4") else CLIPS[name][0]):
      raise ValueError("source")
    vf="fps=20,select="+"+".join(f"between(n\\,{a*20}\\,{b*20-1})" for a,b in cuts)+",scale=640:384"
    cmd=["ffmpeg","-v","error","-i",str(source),"-vf",vf,"-fps_mode","passthrough",
         "-frames:v",str(sum((b-a)*20 for a,b in cuts)),"-pix_fmt","bgr24","-f","rawvideo","-"]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
      for a,b in cuts:
        n=(b-a)*20
        data=np.frombuffer(proc.stdout.read(n*384*640*3),np.uint8).reshape(n,384,640,3)
        np.save(lab/"minilab/aux"/f"clip{a}.npy",data)
      if proc.wait():raise RuntimeError(name)


if __name__=="__main__":
  cache(Path(sys.argv[1]))
