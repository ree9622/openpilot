"""Offline comparison only. Never construct a substitute control or modelV2 message."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import onnxruntime as ort
from video_compare import frames, infer, MODELS


def decode(raw, old):
  if raw.shape != (6524 if old else 2580,) or not np.isfinite(raw).all():
    raise ValueError("Unexpected model output")
  # Old layout follows driving.h. The modern slices come from ONNX metadata.
  lane = 5*(33*15*2+1)+528 if old else 528
  lead = lane+8+264+2*(6*4*2+3) if old else 2051
  logits = np.r_[raw[lane+1:lane+8:2], raw[lead:lead+3]]
  return 1/(1+np.exp(-np.clip(logits.astype(float), -60, 60)))


class Bridge:
  def __init__(self, path, old):
    self.old = old
    expected = "50c7fc8565ac69a4b9a0de122e961326820e78bf13659255a89d0ed04be030d5" if old else MODELS.get(path.name)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
      raise ValueError("Unknown model layout")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.log_severity_level = 3
    self.session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
    self.reset()

  def reset(self):
    self.last = None
    self.state = {i.name: np.zeros(i.shape, np.uint8 if i.type == "tensor(uint8)" else np.float32)
                  for i in self.session.get_inputs()}
    self.state["traffic_convention"][0, 0] = 1
    if not self.old:
      self.state["action_t"][:] = (.2, .3)

  def step(self, image):
    if image.shape != (2, 6, 128, 256) or image.dtype != np.uint8:
      raise ValueError("Expected two six-plane YUV views")
    if self.old:
      for key, view in zip(("input_imgs", "big_input_imgs"), image):
        buf = self.state[key][0]
        buf[:6] = buf[6:]
        buf[6:] = view
      raw = self.session.run(["outputs"], self.state)[0][0]
      self.last = raw
      result = decode(raw, True)
      self.state["initial_state"] = raw[None, -512:].copy()
      return result
    self.last = infer(self.session, self.state, image)
    return decode(self.last, False)


def compare(root, path, length):
  if length < 1:
    raise ValueError("Empty sample")
  old = Bridge(Path(__file__).resolve().parents[2]/"selfdrive/modeld/models/supercombo.onnx", True)
  latest = Bridge(root/"latest.onnx", False)
  samples = frames(path, length)
  try:
    for frame, image in enumerate(samples):
      print(json.dumps(dict(frame=frame, c2=old.step(image).tolist(), latest=latest.step(image).tolist())))
  finally:
    samples.close()


if __name__ == "__main__":
  compare(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
