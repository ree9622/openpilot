import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from camera_download import download
from camera_index import CameraIndex, build
from turn_feed import report_events, stream

LINE = "AA: turn ev 4 side 1 angle -1 -> icon 70 near display 13 bar 90 d 239 name=private"
FIX = dict(lat=37., lon=127., bearing=0, age_ms=30, accuracy_m=5, road="테스트로", direction_code=1)


class TestTurnFeed(unittest.TestCase):
  def test_both_formats_and_reset(self):
    rows = list(stream(report_events([LINE, LINE.replace("near ", "").replace("side 1", "side 2"),
                                      LINE.split(" near")[0], "AA: rerouting"])))
    self.assertEqual([x["raw_distance"] for x in rows], [239, 239, None, None])
    self.assertEqual([x["maneuver"] for x in rows], ["left", "right", "left", "reset"])
    self.assertTrue(all(x["angle_deg"] is None and not x["verified"] for x in rows))
    self.assertNotIn("private", json.dumps(rows))

  def test_receiver(self):
    event = dict(kind="aa", fields=dict(ev=19, aa_side=3, aa_d=-1), age_ms=10, seq=1)
    result = list(stream([{"settings": {}}, event]))[0]
    self.assertEqual(result["maneuver"], "destination")
    self.assertIsNone(result["raw_distance"])
    self.assertEqual(list(stream([dict(event, fields={"ev": 45})]))[0]["maneuver"], "unknown")
    for events in ([event, event], [dict(event, age_ms=2600)], [dict(event, fields={"ev": True})]):
      with self.assertRaises(ValueError):
        list(stream(events))

  def test_incomplete_download(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp)/"source.csv"
      path.write_bytes(b"kept")
      header = dict(fileName="카메라", totalCount=2, columList=[],
                    tableVO=dict(colNmList=[], svcTableNm="table"))
      with patch("camera_download.fetch", side_effect=[header, [{}]]):
        with self.assertRaises(ValueError):
          download(path)
      self.assertEqual(path.read_bytes(), b"kept")

  def test_join(self):
    with tempfile.TemporaryDirectory() as tmp:
      csv_path, path = Path(tmp)/"test.csv", Path(tmp)/"db"
      point = ["서울", 37.001, 127, 1, 60, "2026-04-01", "테스트로", "01", ""]
      with csv_path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow("시도명 위도 경도 도로노선방향 제한속도 데이터기준일자 도로노선명 단속구분 단속구간위치구분".split())
        for lat, speed in [(37.001, 60), (37.001, 60), (37.0012, 0), (37.008, 50), (37.0081, 60)]:
          point[1], point[4] = lat, speed
          w.writerow(point)
      counts = build(csv_path, path)
      self.assertEqual((counts["indexed"], counts["duplicate"], counts["excluded"]), (3, 1, 1))
      index = CameraIndex(path)
      try:
        event = next(report_events([LINE]))
        obs = list(stream([dict(event, fix=FIX), event], index))
        self.assertEqual(obs[0]["camera"]["ahead_m"], 111)
        self.assertFalse(obs[0]["camera"]["speed_enforcement_verified"])
        self.assertEqual(obs[1]["camera"]["status"], "no_fix")
        self.assertNotIn("테스트로", json.dumps(obs, ensure_ascii=False))
        for change in (dict(bearing=180), dict(road="옆길"), dict(direction_code=2), dict(lon=127.001)):
          self.assertEqual(index.lookup(dict(FIX, **change))["status"], "no_match")
        for change in (dict(age_ms=2000), dict(accuracy_m=25), dict(bearing=float("nan"))):
          self.assertEqual(index.lookup(dict(FIX, **change))["status"], "invalid_fix")
        self.assertEqual(index.lookup(dict(FIX, lat=37.007))["status"], "ambiguous")
      finally:
        index.db.close()
