"""Offline profiling and dynamic integer weights on the pinned FP32 graph."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time
import numpy as np
import onnxruntime as ort
from io_bridge import Bridge
from video_compare import infer, MODELS

FP="45e2c91d0fe51038af9a3194e537eec8b088381f7e0c586a9180d3d42241cfed"


def digest(p):
  return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare(root):
  from onnxruntime.quantization import quantize_dynamic, QuantType
  work=root/"minilab"
  work.mkdir(exist_ok=True)
  src=root/"mnn/fp.onnx"
  if digest(src)!=FP: raise ValueError("FP32 source")
  images=np.fromfile(root/"input.raw","u1").reshape(32,2,6,128,256)
  opts=ort.SessionOptions()
  opts.intra_op_num_threads=2
  opts.enable_profiling=True
  opts.profile_file_prefix=str(work/"ops")
  opts.log_severity_level=3
  session=ort.InferenceSession(str(src),opts,providers=["CPUExecutionProvider"])
  state={i.name:np.zeros(i.shape,np.uint8 if i.type=="tensor(uint8)" else np.float32) for i in session.get_inputs()}
  state["traffic_convention"][0,0]=1
  state["action_t"][:]=(.2,.3)
  for x in images[:10]: infer(session,state,x)
  cost=Counter()
  for event in json.loads(Path(session.end_profiling()).read_text()):
    if event["cat"]=="Node" and event["name"].endswith("_kernel_time"):
      cost[event["args"]["op_name"]]+=event["dur"]
  print("profile us",cost,flush=True)
  target=work/"linear8.onnx"
  quantize_dynamic(str(src),str(target),op_types_to_quantize=["MatMul","Gemm"],
                   weight_type=QuantType.QInt8,per_channel=True)
  print("sha",digest(target),target.stat().st_size,flush=True)
  MODELS.update({src.name:FP,target.name:digest(target)})
  for path in (root/"latest.onnx",src,target):
    b=Bridge(path,False)
    timings=[]
    for _ in range(3):
      b.reset()
      for i,x in enumerate(images):
        start=time.perf_counter()
        b.step(x)
        if i: timings.append((time.perf_counter()-start)*1000)
    print(path.name,np.percentile(timings,[50,95]),flush=True)


def compare_wonju(root):
  from wonju_eval import replay,evaluate
  from still_infer import LINEAR
  work=root/"minilab"
  MODELS.update({"fp.onnx":FP,"linear8.onnx":LINEAR})
  rows=replay(root,[root/"mnn/fp.onnx",work/"linear8.onnx"])
  result={k:evaluate(rows,k) for k in ("c2","latest","fp","linear8")}
  (work/"slim_wonju.json").write_text(json.dumps(dict(summary=result,rows=rows),indent=2))


if __name__=="__main__":
  root=Path(sys.argv[1])
  prepare(root)
  compare_wonju(root)
