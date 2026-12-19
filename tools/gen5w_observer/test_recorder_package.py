from pathlib import Path
import unittest


class RecorderPackageTest(unittest.TestCase):
  def test_restrictions(self):
    root = Path(__file__).resolve().parent / "recorder"
    meta = dict(line.split("=", 1) for line in (root / "NEMESIS.data").read_text().splitlines() if "=" in line)
    self.assertLessEqual(len(meta["short-desc"].encode("utf-8")), 64)
    self.assertEqual(meta["type"], "application")
    self.assertEqual(meta["path"], "record.sh")
    script = (root / meta["path"]).read_bytes()
    self.assertNotIn(b"\r", script)
    self.assertIn(b"setsid /system/bin/dalvikvm", script)
    self.assertIn(b"ANDROID_DATA=", script)
    self.assertIn(b'K5Record/enable.txt', script)
