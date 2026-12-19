import unittest
import replay


class ReplayCoverage(unittest.TestCase):
  def test_cases_and_unexpected_mismatches(self):
    rows = replay.evaluate()
    self.assertEqual(len({(r["group"], r["case"]) for r in rows}), 47)
    self.assertEqual(len(rows), 47)
    known = {"정지에 가까운 제한값", "옆 도로 6m", "고가 아래 겹친 도로"}
    unexpected = [r for r in rows if not r["match"] and r["case"] not in known]
    self.assertFalse(unexpected, unexpected)

  def test_reproducible(self):
    self.assertEqual(replay.evaluate(), replay.evaluate())
