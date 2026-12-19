import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import field_run
from field_build import classify, build
from field_gps import FieldIndex, context_gate, record, sample
from field_sim import simulate


class FieldTests(unittest.TestCase):
  def test_codes(self):
    self.assertEqual(classify("01+02", ""), ("signal+speed", None))
    self.assertEqual(classify("1+2", ""), ("signal+speed", None))
    self.assertEqual(classify("04", ""), ("parking", None))
    self.assertEqual(classify("3", ""), ("traffic", None))
    self.assertEqual(classify("99", "1"), ("other", "start"))
    self.assertEqual(classify("2", "02"), ("signal", "end"))
    self.assertEqual(classify("99", ""), ("other", None))
    self.assertEqual(classify("77", "9"), ("unknown", "unknown"))

  def test_quality(self):
    gps = SimpleNamespace(latitude=37., longitude=127., flags=1, accuracy=3, speed=10,
                          bearingDeg=-10, bearingAccuracyDeg=2, timestamp=10000)
    msg = SimpleNamespace(valid=True, gpsLocationExternal=gps, logMonoTime=1000000000)
    self.assertEqual(sample(msg, 1100000000, 10030), (37., 127., 350, 3))
    self.assertEqual(sample(msg, 3100000000, 10030), "stale")
    self.assertEqual(sample(msg, 1100000000, 15000), "stale")
    for key, value, expected in [("speed", 0, "stationary_or_speed_invalid"),
                                 ("flags", 0, "no_fix"), ("accuracy", 16, "poor_position"),
                                 ("bearingAccuracyDeg", 45, "poor_heading"),
                                 ("latitude", float("nan"), "invalid")]:
      old = getattr(gps, key)
      setattr(gps, key, value)
      self.assertEqual(sample(msg, 1100000000, 10030), expected)
      setattr(gps, key, old)

  def test_layers(self):
    results = simulate()
    for name, stats in results.items():
      expected = ("consistent" if name in ("same", "both") else
                  "held" if name in ("gps_only", "level_missing") else "excluded")
      self.assertEqual(stats, {"geometry": 480, expected: 480})
    self.assertEqual(context_gate("a", 1, "ground", "b", 1, "ground"), "other_road")

  def test_capture(self):
    with tempfile.TemporaryDirectory() as tmp:
      src, db = Path(tmp)/"data.csv", Path(tmp)/"field.db"
      src.write_text("시도명,위도,경도,도로노선방향,도로노선명,제한속도,단속구분,단속구간위치구분\n"
                     "가상,37.001,127,01,테스트로,0,04,\n", encoding="utf8")
      self.assertEqual(build(src, db)["indexed"], 1)
      index = FieldIndex(db)
      try:
        rows = []
        counts = record(index, lambda: (37, 127, 0, 4), rows.append, .12,
                        lambda: [{"maneuver":"left"}] if not rows else [])
        self.assertEqual(counts, {"unknown_road_or_direction": 1, "turns": 1})
        self.assertEqual(rows[-1]["gps"]["candidate_types"], ["parking"])
        self.assertNotIn("reference_kph", str(rows))
        self.assertNotIn("latitude", str(rows))
        self.assertNotIn("테스트로", str(rows))
        self.assertEqual(index.lookup((37, 127, 180, 4))["status"], "no_candidate")
      finally:
        index.db.close()

  def test_launcher(self):
    with tempfile.TemporaryDirectory() as tmp:
      folder = Path(tmp)
      for name in field_run.FILES:
        (folder/name).write_bytes(b"placeholder")
      (folder/"checksums.json").write_text(json.dumps(
        {k:hashlib.sha256(b"placeholder").hexdigest() for k in field_run.FILES}))
      calls = []
      def stub(address, key, port, cmd, **kwargs):
        calls.append(cmd)
        if "data" in kwargs:
          with zipfile.ZipFile(io.BytesIO(kwargs["data"])) as z:
            self.assertEqual(set(z.namelist()), set(field_run.FILES))
        return b'{"summary":{"no_candidate":2}}\n'
      with patch.object(field_run, "BASE", folder), patch.object(field_run, "remote", stub):
        self.assertEqual(field_run.runner("192.168.1.2", "key", 8022, 2, folder), {"no_candidate":2})
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(list(folder.glob("result-*.jsonl"))), 1)
        with self.assertRaises(ValueError):
          field_run.runner("192.168.1.2", "key", 8022, 2, folder, "../")
        (folder/"field.db").write_bytes(b"wrong")
        with self.assertRaises(ValueError):
          field_run.pack(folder, "192.168.1.2")
