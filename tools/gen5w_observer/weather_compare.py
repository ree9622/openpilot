"""No geolocation extraction or vehicle control. Use only the pinned public clips."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from video_compare import frames, metrics, MODELS
from io_bridge import Bridge

CLIPS = {
  "korea.webm": ("b4db87354dacb055f84b701048ecf0829678bb95f53197f9a5055ff54d0fe4ff", [10, 60, 120]),
  "bolide.webm": ("1ffe991a6567707d3c9a14417362c6a35f3716027a04b2fea914e86d856bc5eb", [0]),
  "rain.webm": ("3b489d0250f84a7d22a1a1a4842f3771b3380b0a05f15d2e3fbecf6d1c87a068", [10, 55, 120]),
}


def replay(root):
  models = [Bridge(Path(__file__).resolve().parents[2]/"selfdrive/modeld/models/supercombo.onnx", True),
            Bridge(root/"latest.onnx", False), Bridge(root/"dense.onnx", False)]
  with ThreadPoolExecutor(3) as pool:
    for name, (digest, starts) in CLIPS.items():
      path = root/name
      if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
      rows, common = [], []
      for start in starts:
        for m in models:
          m.reset()
        for image in frames(path, 128, start, native=True):
          common.append(list(pool.map(lambda m: m.step(image), models)))
          rows.append([models[1].last, models[2].last])
      if len(rows) != len(starts)*128:
        raise ValueError("Truncated clip")
      result = metrics(np.array(rows))
      delta = np.abs(np.array(common)[:, 0]-np.array(common)[:, 1])
      result.update(c2_lane_delta=float(delta[:, :4].mean()), c2_lead_delta=float(delta[:, 4:].mean()))
      print(name, json.dumps(result), flush=True)


if __name__ == "__main__":
  replay(Path(sys.argv[1]))
