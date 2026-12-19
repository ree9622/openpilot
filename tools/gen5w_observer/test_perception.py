import unittest
from dataclasses import replace
from lead_replay import Confirmation, evaluate, scenarios


class LeadTests(unittest.TestCase):
  def test_events(self):
    events = evaluate()
    self.assertEqual(events["steady_0"]["first"], .2)
    self.assertEqual(events["steady_12"]["first"], .1)
    for name, row in events.items():
      self.assertEqual(row["confirmed"], name.startswith(("steady", "coincident")), name)

  def test_resets(self):
    frames = next(scenarios())[2]
    for bad in (dict(track=19), dict(t=.05), dict(probability=.1), dict(vision_x=float("nan")), dict(age=-1)):
      state = Confirmation()
      result = [state.accept(replace(f, **bad) if i == 3 else f) for i, f in enumerate(frames)]
      self.assertEqual(result.index(True), 8)
    state = Confirmation()
    self.assertEqual([state.accept(f) for f in frames[:3]+frames[6:]].index(True), 7)
