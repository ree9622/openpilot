import csv
import subprocess
import unittest


class RoadProbeTests(unittest.TestCase):
  def test_road_contract(self):
    lines = ["9900,0,123,456,1,1,0,2,122,42,233,111", "9901,0,5,6,0,0,1,0",
             "null", "7499,0,5,6,1,0,0,0", "10001,0,5,6,1,0,0,0",
             "9999,-4", "9999,0,1,2,1,1,0,1", "9999,0,1,2,1,7,0,0",
             "9999,0,1,2,1,0,0,33", "9999,0,1,2,1,1,0,1,3,=BAD",
             "7500,0,1,2,1,0,0,0", "9999,0,1,2,0,0,0,32"+",1,2"*32]
    proc = subprocess.run(["java","-cp","out/classes","RoadProbe","--fixtures"],
                          input="\n".join(lines)+"\n",capture_output=True,text=True,check=True,timeout=10)
    rows = list(csv.reader(proc.stdout.splitlines()))
    self.assertTrue(all(len(row)==10 for row in rows))
    self.assertEqual(rows[0][3:], ["123","456","1","1","0","2","122:42|233:111"])
    self.assertEqual(rows[1][6:8], ["0","1"])
    self.assertEqual([r[1] for r in rows], ["ok","ok","absent","stale","stale","source_error",
                                           "invalid","unsupported_flags","invalid","invalid","ok","ok"])
    self.assertNotIn("BAD",proc.stdout)
