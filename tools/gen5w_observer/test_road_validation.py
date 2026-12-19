import unittest
from road_validation import DirectionHistory, check_point, compare, evaluate


class ValidationTests(unittest.TestCase):
  def test_direction_latch(self):
    d = DirectionHistory()
    self.assertTrue(d.accept(0,0,359))
    self.assertTrue(d.accept(1,0,1))
    self.assertFalse(d.accept(2,0,80))
    self.assertFalse(d.accept(3,0,359))
    self.assertTrue(d.accept(4,4,90))
    self.assertFalse(d.accept(5,3,90))
    self.assertFalse(d.accept(6,7,90))

  def test_limits_and_tradeoff(self):
    self.assertTrue(check_point(-2,2))
    self.assertFalse(check_point(2.1,2))
    self.assertFalse(check_point(0,float("nan")))
    self.assertFalse(check_point(0,5))  # a genuine warning could also be suppressed

  def test_no_ground_truth_dependency(self):
    rows = evaluate()
    result = compare(rows)
    flipped = [dict(row,expected=not row["expected"],route="x",control_expected=False) for row in rows]
    self.assertEqual(result["filtered"],compare(flipped)["filtered"])
    self.assertEqual(result["before"]["samples"],13312)
    totals = result["after"]["results"]["total"]
    self.assertEqual(totals["live"]["fp"],896)
    self.assertEqual(totals["supplement"]["fp"],896)
    self.assertEqual(totals["live_control_candidate"]["fp"],896)
    self.assertEqual(result["after"]["results"]["고가와 지상 도로 겹침"]["supplement"]["fp"],896)
