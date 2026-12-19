from dataclasses import replace
import unittest
from curve_replay import View, review, experiment


class CurveTests(unittest.TestCase):
  def test_decisions(self):
    v = View(20, 60, .01, .009)
    self.assertEqual(review(v), "review")
    for changes, reason in [
        (dict(speed_ms=10), "low"), (dict(camera_curvature=-.01), "disagree"),
        (dict(camera_age_ms=-1), "camera_unknown"), (dict(fork=True), "road_unknown"),
        (dict(distance_m=121), "outside_window"), (dict(map_age_ms=2501), "road_unknown"),
        (dict(speed_ms=float("nan")), "invalid"), (dict(confidence=.5), "camera_unknown")]:
      self.assertEqual(review(replace(v, **changes)), reason)

  def test_tradeoff(self):
    result = experiment()
    self.assertLess(result["combined"]["fp"], result["map_only"]["fp"])
    self.assertGreater(result["combined"]["fn"], result["map_only"]["fn"])
