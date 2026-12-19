import unittest
try:
  import numpy as np
  from public_score import boundaries, centre
  from scene_diff import windows
  from event_review import trace
except ModuleNotFoundError as exc:
  if exc.name not in ("numpy","onnxruntime","PIL","cv2"):raise
  windows=None


@unittest.skipIf(windows is None,"offline data dependencies")
class SceneTests(unittest.TestCase):
  def test_consecutive(self):
    p=np.zeros((40,2,7))
    p[:24,0,1]=.95
    self.assertEqual(windows(p),[])
    p[24,0,1]=.95
    self.assertEqual(windows(p)[0]["first"],20)
    p[22,0,1]=.5
    p[22,1,1]=.4
    self.assertEqual(windows(p),[])
    p[22,1,1]=np.nan
    with self.assertRaises(ValueError): windows(p)

  def test_centre_exclusion(self):
    self.assertFalse(centre([(0,.5,.86,.8,.23),(0,.8,.4,.12,.12),(1,.5,.3,.1,.1)]))
    self.assertTrue(centre([(0,.5,.4,.1,.2)]))

  def test_boundaries(self):
    lanes=[dict(norm_x=[a]*72,valid=[a>=0]*72) for a in (-1,.1,.25,.75,.88)]
    np.testing.assert_equal(boundaries(lanes),[160,480])
    self.assertIsNone(boundaries(lanes[:3]))

  def test_trace(self):
    raw=np.zeros(2580)
    raw[917+3:1412:15]=8
    raw[1907:1909]=[24,1]
    self.assertEqual(trace(raw,[0]*7),[0,0,8,8,24,1])
    with self.assertRaises(ValueError):trace(raw[:-1],[0]*7)
