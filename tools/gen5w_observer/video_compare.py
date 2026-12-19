"""Compare the pinned model pair on single-camera public footage, offline."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess
import sys

import numpy as np
import onnxruntime as ort

FILES = {
  "project_video.mp4": "651949922042c223375d40bf8929def97dbb62c6ade651d1f5b08eea47127d5f",
  "challenge_video.mp4": "81062ee3b472732828098c7798a6a459ff239e7add8e94de69042c806dd3369f",
  "harder_challenge_video.mp4": "45879f48cdc43e40771317a7d03c973cb4c45db47f145e28837d9610d121732c",
}
MODELS = {"latest.onnx": "586696c9557db8523c1bf47d21e6dcb6bfd7a6076eab39e550dbaa21cf80840c",
          "dense.onnx": "f6cfd6973172f3ef9642427dd7ccebc1af9d20859980d9ca4bbf64af8609b616"}


def views(buf):
  y, u, v = np.split(np.frombuffer(buf, np.uint8), [524288, 655360])
  planes = y.reshape(512, 1024), u.reshape(256, 512), v.reshape(256, 512)
  narrow = [p[h//4:3*h//4, w//4:3*w//4] for p in planes for h, w in [p.shape]]
  wide = [p.reshape(p.shape[0]//2, 2, p.shape[1]//2, 2).mean((1, 3), dtype=np.float32).astype(np.uint8)
          for p in planes]
  return np.stack([np.stack([a[::2, ::2], a[1::2, ::2], a[::2, 1::2], a[1::2, 1::2], b, c])
                  for a, b, c in (narrow, wide)])


def frames(path, limit=None, start=0, native=False):
  cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf",
         "fps=20,crop=1280:640,scale=1024:512", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"]
  if native:
    cmd[cmd.index("-vf")+1] = "fps=20,crop=iw:iw/2,scale=1024:512"
    cmd[5:5] = ["-ss", str(start)]
  if limit is not None:
    cmd[-1:-1] = ['-frames:v', str(limit)]
  with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
    while True:
      buf = proc.stdout.read(1024*512*3//2)
      if not buf:
        break
      yield views(buf)
    if proc.wait():
      raise RuntimeError(path)


def infer(session, inputs, image):
  inputs["new_img"] = image
  out = dict(zip([o.name for o in session.get_outputs()], session.run(None, inputs)))
  for key in ("state_img_q", "state_desire_q", "state_feat_q"):
    inputs[key] = out["next_" + key]
  if not all(np.isfinite(v).all() for v in out.values()):
    raise ValueError("Invalid model output")
  return out["outputs"][0]


def compare(path, sessions):
  states = []
  for session in sessions:
    state = {i.name: np.zeros(i.shape, np.uint8 if i.type == "tensor(uint8)" else np.float32)
             for i in session.get_inputs()}
    state["traffic_convention"][0, 0] = 1
    state["action_t"][:] = (.2, .3)
    states.append(state)
  with ThreadPoolExecutor(2) as pool:
    return np.array([list(pool.map(infer, sessions, states, [image, image])) for image in frames(path)])


def metrics(rows):
  a, b = rows.astype(float).transpose(1, 0, 2)
  error = np.abs(a-b)
  def prob(x):
    return 1/(1+np.exp(-np.clip(x[:, 2051:2054], -60, 60)))
  return dict(frames=len(a), relative_l2=float(np.linalg.norm(error)/np.linalg.norm(a)),
              lead_mean=float(np.abs(prob(a)-prob(b)).mean()), lead_max=float(np.abs(prob(a)-prob(b)).max()),
              lead_flips=int(np.any((prob(a) >= .5) != (prob(b) >= .5), axis=1).sum()),
              plan_mae=float(error[:, 917:1907].mean()), lane_mae=float(error[:, :528].mean()))


if __name__ == "__main__":
  root = Path(sys.argv[1])
  for name, digest in {**FILES, **MODELS}.items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
      raise ValueError(name)
  opts = ort.SessionOptions()
  opts.intra_op_num_threads = 2
  opts.log_severity_level = 3
  sessions = [ort.InferenceSession(str(root/n), opts, providers=["CPUExecutionProvider"]) for n in MODELS]
  results = []
  for name in FILES:
    results.append(compare(root/name, sessions))
    print(name, json.dumps(metrics(results[-1])), flush=True)
  print("total", json.dumps(metrics(np.concatenate(results))))
