"""Prepare the pinned network for file-only Android benchmarks in a new directory."""
from pathlib import Path
import hashlib
import os
import sys
import numpy as np
import onnx as o


def prepare(src, folder):
  if hashlib.sha256(src.read_bytes()).hexdigest() != "586696c9557db8523c1bf47d21e6dcb6bfd7a6076eab39e550dbaa21cf80840c":
    raise ValueError("Unknown network layout")
  m = o.load(src)
  folder.mkdir()
  os.chdir(folder)
  if m.graph.node[26].input[0] != "div" or m.graph.node[136].output[0] != "view_3":
    raise ValueError("Unexpected split")
  for i in m.graph.initializer:
    if i.data_type == o.TensorProto.FLOAT16:
      i.CopyFrom(o.numpy_helper.from_array(o.numpy_helper.to_array(i).astype(np.float32), i.name))
  for n in m.graph.node:
    if n.op_type == "Cast" and n.attribute[0].i == o.TensorProto.FLOAT16:
      n.attribute[0].i = o.TensorProto.FLOAT
  del m.graph.value_info[:]
  o.checker.check_model(m, full_check=True)
  o.save(o.shape_inference.infer_shapes(m, data_prop=True), "fp.onnx")
  o.utils.extract_model("fp.onnx", "vision.onnx", ["div"], ["view_3"])
  o.utils.extract_model("fp.onnx", "policy.onnx",
                        ["desire", "traffic_convention", "action_t", "state_desire_q", "state_feat_q", "view_3"],
                        ["outputs", "next_state_desire_q", "next_state_feat_q"])
  import MNN  # initializes native bindings
  import _tools
  _tools.mnnconvert(["MNNConvert", "-f", "ONNX", "--modelFile", "vision.onnx",
                     "--MNNModel", "vision.mnn", "--bizCode", "offline"])
  if not Path("vision.mnn").stat().st_size:
    raise ValueError("Missing vision model")


if __name__ == "__main__":
  prepare(Path(sys.argv[1]), Path(sys.argv[2]))
