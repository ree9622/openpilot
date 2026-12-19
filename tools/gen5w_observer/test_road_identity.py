import unittest
from dataclasses import replace
from road_identity import BASE, OTHER, match, experiment


class RoadTests(unittest.TestCase):
  def test_match(self):
    self.assertTrue(match(BASE, BASE, 2500))
    self.assertFalse(match(BASE, BASE, 0, True))
    for age in (2501, -1, float("nan")):
      self.assertFalse(match(BASE, BASE, age))
    for wrong in (None, OTHER, replace(BASE, direction=1), replace(BASE, overpass=1), replace(BASE, parcel=1)):
      self.assertFalse(match(wrong, BASE, 1))
    bad = replace(BASE, direction=2)
    self.assertFalse(match(bad, bad, 1))

  def test_replay(self):
    result = experiment()
    self.assertEqual(result['advisory']['live']['fp'], 336)
    self.assertEqual(result['advisory']['live']['fn'], 128)
    for key, row in result["before"].items():
      self.assertEqual(row["fp"], 896)
      self.assertLess(result["after"][key]["fp"], 896)
      self.assertGreater(result["after"][key]["fn"], row["fn"])
    self.assertEqual(experiment(True)["trips"], 1024)
