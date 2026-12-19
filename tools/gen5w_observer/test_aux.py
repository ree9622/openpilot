import unittest
try:
  import cv2
  import numpy as np
  from signal_eval import match
  from road_marks import distance,markings
  from track_aux import Tracker
except ModuleNotFoundError as exc:
  if exc.name not in ("numpy","onnxruntime","cv2"):raise
  match=None


@unittest.skipIf(match is None,"offline vision dependencies")
class AuxTests(unittest.TestCase):
  def test_one_to_one(self):
    got=match([(1,10,10,4,4),(2,70,40,10,8)],[(1,9,9,.9),(1,10,10,.8),(3,70,40,.7)])
    self.assertEqual(got.sum(axis=0).tolist(),[1,2,1])

  def test_horizon(self):
    self.assertIsNone(distance(220))
    self.assertIsNone(distance(float("nan")))
    self.assertGreater(distance(240),distance(290))

  def test_markings(self):
    im=np.zeros((384,640,3),np.uint8)
    self.assertFalse(markings(im))
    im[279:283,180:450]=240
    self.assertIn("stop",[r[0] for r in markings(im)])
    im.fill(0)
    for x in range(240,410,18):im[268:274,x:x+9]=220
    self.assertIn("cross",[r[0] for r in markings(im)])

  def test_track_lifetime(self):
    tracker=Tracker()
    for x in range(140,301,20):
      found=tracker.step([(3,x,285,45,80,.9)])
    self.assertTrue(found[0]["entry"])
    self.assertFalse(tracker.step([])[0]["entry"])
    for _ in range(3):self.assertFalse(any(t["entry"] for t in tracker.step([])))
    self.assertFalse(tracker.live)
