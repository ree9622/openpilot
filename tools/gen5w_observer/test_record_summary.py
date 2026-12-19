import tempfile
import unittest
from pathlib import Path
from record_summary import analyze


class RecordSummaryTest(unittest.TestCase):
  def parse(self, rows):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp)/"K5-nav-1700000000000.txt"
      path.write_bytes(("elapsed_ms kind raw_fields\n"+rows).encode())
      return analyze(path)

  def test_old(self):
    self.assertEqual(self.parse("")["end"], "empty")
    data = self.parse("101 cluster_turn display_milli=1900 unit_code=1\n102 scc_invalid navivalidity=0\n")
    self.assertEqual(data["end"],"unconfirmed")
    self.assertEqual(data["distinct_turn_values"],1)

  def test_quiet(self):
    data=self.parse("0 start version=2\n10000 heartbeat active=1\n11000 stop reason=1\n")
    self.assertEqual(data["end"],"timer")
    self.assertEqual(data["counts"]["heartbeat"],1)
    self.assertEqual(data["largest_gap_ms"],10000)

  def test_filter(self):
    data=self.parse("1 aa ev=4 aa_d=10\n0 aa ev=1\n3 aa destination=123\n4 scc_raw navivalidity=0\n5 stop reason=3\n7 aa ev=2\n")
    self.assertEqual(data["aa_distance_candidates"],1)
    self.assertEqual(data["malformed"],4)
    self.assertEqual(data["end"],"input_closed")
    self.assertNotIn("destination",str(data))
