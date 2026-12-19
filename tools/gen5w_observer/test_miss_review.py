import unittest
from dataclasses import replace
from lead_replay import scenarios
from curve_replay import View, experiment
from miss_review import early_lead, curve_candidate, leads


class MissReviewTests(unittest.TestCase):
  def test_early(self):
    frames = next(scenarios())[2][:2]
    self.assertEqual(early_lead(frames), "early_review")
    for changes in (dict(t=.01), dict(age=.2), dict(track=2), dict(probability=.6), dict(vision_y=1)):
      self.assertEqual(early_lead([frames[0], replace(frames[1], **changes)]), "unknown")
    self.assertEqual(leads()["with_early"], {"fp": 4, "fn": 0})

  def test_curve(self):
    self.assertEqual(experiment(curve_candidate)["combined"], dict(samples=256, fp=14, fn=14))
    v = View(15, 45, .01, .008)
    self.assertEqual(curve_candidate(v), "review")
    for changes in (dict(camera_age_ms=450), dict(camera_curvature=-.008), dict(confidence=.8), dict(fork=True)):
      self.assertNotEqual(curve_candidate(replace(v, **changes)), "review")
