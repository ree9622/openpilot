from pathlib import Path
import tempfile
import unittest
from device_bench import PAIR_HEADER, pair_summary

try:
  import numpy as np
  from project_paths import paths
  from wonju_eval import evaluate
except ModuleNotFoundError as e:
  if e.name not in ("numpy","onnxruntime","cv2"):
    raise
  evaluate=None


class PairTests(unittest.TestCase):
  def test_records(self):
    with tempfile.TemporaryDirectory() as tmp:
      p=Path(tmp)/"log"
      data=",".join(PAIR_HEADER)+"\n"+"".join(f"{i},{i*50},1,8,2,10,6,11"+",0.8"*14+"\n" for i in range(32))
      p.write_text(data)
      self.assertEqual(pair_summary(p)["overlap_frames"],32)
      for bad in (data.replace(",0.8",",nan",1),data.replace("1,50,","1,51,",1),
                  data.replace(",6,11",",9,11"),data.split("31,1550")[0]):
        p.write_text(bad)
        with self.assertRaises(ValueError):
          pair_summary(p)

  @unittest.skipIf(evaluate is None,"offline model environment required")
  def test_projection_and_labels(self):
    for old,length,index in [(True,6524,991),(False,2580,917)]:
      row=np.zeros(length)
      if old:
        row[1981]=10
      row[index+1]=3
      self.assertEqual(paths(row,old)[2][0,1],3)
      with self.assertRaises(ValueError):
        paths(row[:-1],old)
    r=evaluate([dict(labels=[20,None,1],model=[40,300,.49]),
                dict(labels=[None,250,None],model=[0,251,.9])],"model")
    self.assertEqual((r["points"],r["within20"],r["fn"],r["fp"]),(2,2,1,0))
