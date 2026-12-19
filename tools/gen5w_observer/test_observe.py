import hashlib
import hmac
import os
import socket
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from observe import Receiver, PORT, pairing, settings

KEY = os.urandom(32).hex().encode("ascii")


def sign(text):
  data = text.encode("ascii")
  return data + hmac.new(KEY, data, hashlib.sha256).digest()


class TestReceiver(unittest.TestCase):
  def test_raw_separation(self):
    for invalid in ("scc_invalid navivalidity=0 nextcamdist=1023", "scc_raw navivalidity=0", "cluster_turn display_milli=1900", "aa nextcamtype=2"):
      self.assertIsNone(Receiver(KEY).parse(sign("obs1 4000 1 "+invalid),4000))

  def test_auth(self):
    p = sign("obs1 4000 1 warning warndist=90")
    r = Receiver(KEY)
    for bad in (p[:-1], b"x"+p[1:], b"", b"B"*513):
      self.assertIsNone(r.parse(bad, 4000))
    self.assertEqual(r.parse(p, 4000)["fields"], {"warndist": 90})
    self.assertIsNone(r.parse(p, 4000))

  def test_reject(self):
    r = Receiver(KEY)
    for s in ("test 4000 1 warning", "obs1 4000 0 warning", "obs1 4000 1 turn lat=0",
              "obs1 4000 1 turn dist=1 dist=2", "obs1 4000 1 unknown", "obs1 4000 1 sign speedlimit=1.2",
              "obs1 1499 1 sign", "obs1 4501 1 warning", "obs1", "obs1 4000 1 aa dist=1234567"):
      self.assertIsNone(r.parse(sign(s), 4000), s)
    self.assertEqual(r.last, 0)

  def test_settings(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder)
      (path / "OPKRNaviSelect").write_text("7")
      (path / "StockNaviSpeedEnabled").write_text("invalid")
      (path / "Other").write_text("8")
      self.assertEqual(settings(path), {"OPKRNaviSelect": 7})

  def test_capture_summary(self):
    from report import summarize
    import json
    rows = [{"settings":{"StockNaviSpeedEnabled":0,"OPKRNaviSelect":4}},
            {"seq":1,"kind":"ready","fields":{}},
            {"seq":3,"kind":"warning","fields":{"warndist":340}}]
    result = list(summarize(iter(map(json.dumps, rows))).values())
    self.assertEqual(len(result[0]), 5)
    self.assertEqual(result[2], {"warning.warndist":1})
    self.assertEqual(result[3], 1)

  def test_disk_session(self):
    import json
    import sys
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
      path = Path(folder) / "pair"
      path.write_text("127.0.0.1\n" + KEY.decode() + "\n")
      out = Path(folder) / "result"
      p = subprocess.Popen([sys.executable, "observe.py", str(path), "--seconds", "2", "--out", str(out)],
                           stdout=subprocess.PIPE)
      self.assertEqual(p.stdout.readline().strip(), b"ready")
      for mode in ("test", "obs1", "obs1"):
        client.sendto(sign("%s %s 1 warning warndist=100" % (mode, int(time.time()*1000))), ("127.0.0.1", PORT))
      self.assertEqual(json.loads(p.communicate(timeout=5)[0]), {"warning":1,"rejected":2})
      self.assertEqual(p.returncode, 0)
      self.assertEqual(len(out.read_text().splitlines()), 2)

  def test_loopback(self):
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
      sock.bind(("127.0.0.1", PORT))
      sock.settimeout(2)
      path = Path(folder) / "nav-pair.txt"
      path.write_text("127.0.0.1\n" + KEY.decode() + "\n")
      r = Receiver(pairing(path)[1], test=True)
      proc = subprocess.Popen(["java", "-cp", "out/classes", "NavProbe", str(path), "--stdin"],
                              stdin=subprocess.PIPE)
      now = datetime.now()
      def stamp(seconds):
        return (now + timedelta(seconds=seconds)).strftime("%m-%d %H:%M:%S.%f")[:-3]
      lines = [
        stamp(-10)+" I/ClusterService( 1): NaviCluster.updateNaviWarnDist() warnDist=400",
        stamp(0)+" I/Other( 1): NaviCluster.updateNaviWarnDist() warnDist=400",
        stamp(0)+" I/ClusterService( 2): NaviCluster.updateNaviWarnDist() warnDist=310 lat=37 name=private",
        stamp(0)+" D/ClusterService(22): NaviCluster.updateSLIFNaviInformation() speedLimit: 60",
        stamp(0)+" I/HMG-API ( 3): [KP] AA: turn ev 7 dist=320 address=private",
        stamp(0)+" I/HMG-API( 3): CarPlay: maneuver direction=3",
        stamp(0)+" I/HMG-API ( 1079): [wireless-carplay-aa] AA: turn ev 4 side 1 angle -1 -> icon 70 display 13 bar 90 d 239 name=private",
        stamp(0)+" I/HMG-API( 3): AA: rerouting",
        stamp(0)+" I/ClusterService( 1): NaviCluster.updateTBTInfo() unrelated=4",
        stamp(0)+" I/ClusterService( 1): NaviCluster.updateSCC_HU_Navi_P() naviValidity: 0 nextCamDist: 1023",
        stamp(0)+" I/ClusterService( 1): NaviCluster.updateSCC_HU_Navi_P() naviValidity: 1 nextCamDist: 34 nextCamSpdLimit: 4 lat=37",
        stamp(0)+" I/NavigationCluster( 1): updateTBTSubInfo() distance: 1.9 unit: 1",
        stamp(0)+" I/ClusterService( 1): NaviCluster.updateSCC_HU_Navi_P() nextCamDist: 34",
        stamp(0)+" I/ClusterService( 1): NaviCluster.updateSCC_HU_Navi_P() naviValidity: 0 naviValidity: 1",
      ]
      proc.communicate(("\n".join(lines)+"\n").encode(), timeout=6)
      self.assertEqual(proc.returncode, 0)
      for kind, fields in (("warning", {"warndist":310}), ("sign", {"speedlimit":60}),
                           ("aa", {"ev":7,"dist":320}), ("cp", {"direction":3}),
                           ("aa", {"ev":4,"aa_side":1,"aa_angle":-1,"aa_icon":70,"aa_display":13,"aa_bar":90,"aa_d":239}),
                           ("reroute", {}), ("turn", {}), ("scc_invalid", {"navivalidity":0}),
                           ("scc_raw", {"navivalidity":1,"nextcamdist":34,"nextcamspdlimit":4}),
                           ("cluster_turn", {"display_milli":1900,"unit_code":1})):
        packet = sock.recv(513)
        self.assertNotIn(b"private", packet)
        self.assertNotIn(b"lat=", packet)
        now_ms = int(time.time()*1000)
        self.assertIsNone(Receiver(KEY).parse(packet, now_ms))
        event = r.parse(packet, now_ms)
        self.assertEqual((event["kind"], event["fields"]), (kind, fields))
      sock.settimeout(0.1)
      with self.assertRaises(socket.timeout):
        sock.recv(513)
