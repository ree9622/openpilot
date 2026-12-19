import unittest
try:
  import numpy as np
  from io_bridge import decode
except ModuleNotFoundError as e:
  if e.name not in ("numpy", "onnxruntime"):
    raise
  decode = None


@unittest.skipIf(decode is None, "offline ONNX environment required")
class DecodeTests(unittest.TestCase):
  def test_offsets(self):
    for old, width, lane, lead in [(True, 6524, 5483, 5857), (False, 2580, 528, 2051)]:
      raw = np.zeros(width, np.float32)
      raw[lane:lane+8:2] = -9
      raw[lane+1:lane+8:2] = [1, 2, 3, 4]
      raw[lead:lead+3] = [5, 6, 7]
      np.testing.assert_allclose(decode(raw, old), 1/(1+np.exp(-np.arange(1, 8))))

  def test_invalid(self):
    with self.assertRaises(ValueError):
      decode(np.zeros(6524), False)
    with self.assertRaises(ValueError):
      decode(np.full(2580, np.nan), False)
