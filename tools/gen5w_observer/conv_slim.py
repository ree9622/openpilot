"""Calibrate only convolution layers of the linear INT8 model. Offline only."""
from pathlib import Path
import sys
import numpy as np
import onnx
from onnxruntime.quantization import CalibrationDataReader,quantize_static,QuantType,QuantFormat
from io_bridge import Bridge,MODELS
from still_infer import LINEAR


class Samples(CalibrationDataReader):
  def __init__(self,root):
    self.images=iter(np.fromfile(root/"input.raw",np.uint8).reshape(32,2,6,128,256))
    MODELS["linear8.onnx"]=LINEAR
    self.model=Bridge(root/"minilab/linear8.onnx",False)

  def get_next(self):
    x=next(self.images,None)
    if x is None:return None
    state=dict(self.model.state,new_img=x)
    self.model.step(x)
    return state


def build(lab,partial=False):
  root=lab/"minilab"
  src=root/"linear8.onnx"
  out=root/"aux"/("point8.onnx" if partial else "conv8.onnx")
  graph=onnx.load(src).graph
  dims={w.name:list(w.dims) for w in graph.initializer}
  selected=[n.name for n in graph.node if n.op_type=="Conv" and 1536 in dims[n.input[1]]]
  if partial and len(selected)!=4:raise ValueError("unexpected layers")
  quantize_static(str(src),str(out),Samples(lab),op_types_to_quantize=["Conv"],
                  nodes_to_quantize=selected if partial else None,
                  quant_format=QuantFormat.QDQ,activation_type=QuantType.QUInt8,weight_type=QuantType.QInt8,
                  per_channel=True)
  model=onnx.load(out)
  onnx.checker.check_model(model)
  producers={v:n.op_type for n in model.graph.node for v in n.output}
  print(sum(n.op_type=="Conv" and producers.get(n.input[1])=="DequantizeLinear" for n in model.graph.node))


if __name__=="__main__":
  build(Path(sys.argv[1]),"--partial" in sys.argv)
