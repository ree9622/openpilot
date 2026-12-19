"""Offline storage experiment on the pinned driving model, never a device installer."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import onnx
from onnx import helper, numpy_helper
import onnxruntime as ort


def shrink(src, dest, mode):
  if hashlib.sha256(src.read_bytes()).hexdigest() != "586696c9557db8523c1bf47d21e6dcb6bfd7a6076eab39e550dbaa21cf80840c":
    raise ValueError("Unexpected source model")
  model = onnx.load(src, load_external_data=False)
  graph = model.graph
  if mode not in ("tensor", "channel", "dense", "attention"):
    raise ValueError(mode)
  ops = {n.input[1]: n.op_type for n in graph.node if n.op_type in ("Conv", "Gemm", "MatMul")}
  nodes = []
  for tensor in list(graph.initializer):
    if tensor.data_type != onnx.TensorProto.FLOAT16 or len(tensor.dims) < 2 or np.prod(tensor.dims) < 4096:
      continue
    w = numpy_helper.to_array(tensor).astype(np.float32)
    op = ops.get(tensor.name)
    if mode == "dense" and op not in ("Gemm", "MatMul"):
      continue
    if mode == "attention" and op != "MatMul":
      continue
    axis = 1 if op == "MatMul" else 0
    reduce_axes = None if mode == "tensor" else tuple(i for i in range(w.ndim) if i != axis)
    peak = np.max(np.abs(w), axis=reduce_axes, keepdims=True)
    step = np.maximum(peak / 127, 2**-24).astype(np.float16)
    values = np.clip(np.rint(w/step), -127, 127).astype(np.int8)
    scale = step.reshape(()) if mode == "tensor" else step.reshape(-1)
    name = tensor.name
    names = [name + suffix for suffix in ("_i8", "_scale", "_zero")]
    graph.initializer.remove(tensor)
    for data, key in zip((values, np.asarray(scale), np.zeros_like(scale, dtype=np.int8)), names):
      graph.initializer.append(numpy_helper.from_array(data, key))
    nodes.append(helper.make_node("DequantizeLinear", names, [name], axis=axis))
  original = list(graph.node)
  del graph.node[:]
  graph.node.extend(nodes + original)
  onnx.checker.check_model(model, full_check=True)
  with dest.open("xb") as stream:
    stream.write(model.SerializeToString())
  return len(nodes)


def run(path):
  opts = ort.SessionOptions()
  opts.intra_op_num_threads = 2
  opts.log_severity_level = 3
  session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
  inputs = {i.name: np.zeros(i.shape, np.uint8 if i.type == "tensor(uint8)" else np.float32)
            for i in session.get_inputs()}
  inputs["traffic_convention"][0, 0] = 1
  rng = np.random.default_rng(42)
  outputs = []
  for frame in range(16):
    if frame:
      inputs["new_img"] = rng.integers(0, 256, inputs["new_img"].shape, dtype=np.uint8)
    out = dict(zip([i.name for i in session.get_outputs()], session.run(None, inputs)))
    if not all(np.isfinite(x).all() for x in out.values()):
      raise ValueError("Non-finite output")
    outputs.append(out["outputs"])
    for key in ("state_img_q", "state_desire_q", "state_feat_q"):
      inputs[key] = out["next_" + key]
  return np.concatenate(outputs)


def compare(src, dest, mode):
  count = shrink(src, dest, mode)
  ref, candidate = run(src), run(dest)
  error = np.abs(ref.astype(float) - candidate)
  return dict(weights=count, original=src.stat().st_size, converted=dest.stat().st_size,
              shape=ref.shape, mean=float(error.mean()), p99=float(np.percentile(error, 99)),
              max=float(error.max()), relative_l2=float(np.linalg.norm(error)/np.linalg.norm(ref)))


if __name__ == "__main__":
  print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), indent=2))
