"""Cache paired results for the annotated offline comparison."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import sys
import numpy as np
from io_bridge import Bridge
from video_compare import frames
from weather_compare import CLIPS

CASES = [("korea.webm", 10), ("korea.webm", 60), ("korea.webm", 120),
         ("bolide.webm", 0), ("rain.webm", 55)]


def collect(root):
  models = [Bridge(Path(__file__).resolve().parents[2]/"selfdrive/modeld/models/supercombo.onnx", True),
            Bridge(root/"latest.onnx", False)]
  for name in set(n for n,_ in CASES):
    if hashlib.sha256((root/name).read_bytes()).hexdigest() != CLIPS[name][0]:
      raise ValueError(name)
  with ThreadPoolExecutor(2) as pool:
    for name, start in CASES:
      rows, raw = [], []
      for model in models:
        model.reset()
      for image in frames(root/name, 128, start, native=True):
        common = list(pool.map(lambda model: model.step(image), models))
        rows.append(common)
        raw.append([m.last.copy() for m in models])
      if len(rows)!=128:
        raise ValueError("clip length")
      data = np.asarray(rows)
      np.savez(root/(name+str(start)+".npz"), c2=np.stack([x[0] for x in raw]), latest=np.stack([x[1] for x in raw]))
      np.save(root/(name+str(start)+".npy"), data)
      print(name, start, np.round(data.mean(axis=0)[:,1:5],2), flush=True)


if __name__ == "__main__":
  collect(Path(sys.argv[1]))
