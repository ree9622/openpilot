import unittest

import road_matrix as matrix


class RoadMatrix(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.rows = matrix.evaluate()
    cls.summary = matrix.summarize(cls.rows)

  def test_deterministic_coverage_and_counts(self):
    self.assertEqual(self.rows, matrix.evaluate())
    self.assertEqual(self.summary["trips"], 1664)
    self.assertEqual(len({(row["route"], row["trip"], row["elapsed"]) for row in self.rows}), 13312)
    self.assertEqual({row["source"] for row in self.rows}, {"naver-map", "tmap"})
    self.assertEqual({row["kind"] for row in self.rows}, {1, 3, 22})
    self.assertEqual(self.summary["results"]["total"], {
      "live": dict(tp=4480, fp=1408, fn=128, tn=7296),
      "supplement": dict(tp=2816, fp=2688, fn=1792, tn=6016),
      "live_control_candidate": dict(tp=3328, fp=1152, fn=384, tn=8448),
    })

  def test_geo_ambiguity_and_position_errors(self):
    groups = self.summary["results"]
    for name in ("평행도로 6미터", "고가와 지상 도로 겹침"):
      self.assertEqual(groups[name]["supplement"]["fp"], 896)
      self.assertEqual(groups[name]["live_control_candidate"]["fp"], 0)
    for name in ("평행도로 12미터", "직각 교차로", "비스듬한 교차로", "맞은편 차로"):
      self.assertEqual(groups[name]["supplement"]["tn"], 1024)
    for name in ("보고된 위치 오차 12미터", "가로 위치 편향 10미터"):
      self.assertEqual(groups[name]["supplement"]["fn"], 896)
      self.assertEqual(groups[name]["live"]["tp"], 896)
    self.assertEqual(groups["송신 쪽 도로 판정 오류"]["live_control_candidate"]["fp"], 896)
    self.assertEqual(groups["제어 허용 목록에 없는 주소"]["live_control_candidate"]["tn"], 1024)

  def test_outage_boundaries_and_recovery(self):
    for name in ("통신 끊김과 복구", "통신 끊김 중 다른 도로로 전환"):
      for trial in (0, 1, 2):
        with self.subTest(route=name, trial=trial):
          rows = [row for row in self.rows if row["route"] == name and row["trip"] == trial]
          self.assertEqual([row["elapsed"] for row in rows], [0, 1, 2, 2.1, 4, 4.1, 5, 8])
          recovers = name == "통신 끊김과 복구"
          self.assertEqual([row["live"] for row in rows], [True] * 5 + [False, recovers, False])
          self.assertEqual([row["live_control_candidate"] for row in rows],
                           [True] * 3 + [False] * 3 + [recovers, False])
          self.assertEqual([row["supplement"] for row in rows],
                           ([True] * 7 if recovers else [True] + [False] * 6) + [False])
