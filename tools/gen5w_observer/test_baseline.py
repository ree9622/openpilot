"""Offline regression checks against the clean C2 source. No device imports."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "selfdrive/navi"))
import navi_app


class Baseline(unittest.TestCase):
  def test_health_loop_has_no_ping(self):
    tree = ast.parse((ROOT / "selfdrive/thermald/thermald.py").read_text(encoding="utf-8"))
    functions = {x.name:x for x in tree.body if isinstance(x, ast.FunctionDef)}
    def invokes(f):
      return any(isinstance(x, ast.Constant) and x.value == "ping" for x in ast.walk(functions[f]))
    self.assertFalse(invokes("thermald_thread"))
    self.assertTrue(invokes("hw_state_thread"))

  def test_phone_guidance_expiry(self):
    session = navi_app.Session("127.0.0.1", 0)
    msg = {"source":"naver-map", "rgdata":{"vpPosPointLat":1, "vpPosPointLon":1,
           "nSdiType":1, "nSdiDist":340, "nSdiSpeedLimit":60}}
    session.feed(msg, 1)
    def get(t, allowed=(), sim=False):
      return navi_app.snapshot([session], None, t, sim, allowed)[1]
    self.assertEqual(get(1)["cameraDistance"], 340)
    self.assertEqual(get(1)["cameraSpeedLimit"], 60)
    self.assertFalse(get(1)["speedControlAllowed"])
    self.assertFalse(get(3.1, [session.ip])["speedControlAllowed"])
    self.assertFalse(get(5.1))
    session.feed(dict(msg, simulation=True), 6)
    self.assertFalse(get(6))
    self.assertFalse(get(6, [session.ip], True)["speedControlAllowed"])

  def test_section_bump_and_missing_position(self):
    guide = dict(nSdiBlockType=1, nSdiBlockSpeed=70, nSdiBlockDist=2500,
                 nSdiPlusType=22, nSdiPlusDist=90)
    self.assertIsNone(navi_app.safety(guide))
    result = navi_app.safety(dict(guide, vpPosPointLat=1, vpPosPointLon=1))
    self.assertEqual(result["bumpDistance"], 90)
    self.assertTrue(result["sectionControl"])
    self.assertEqual(result["cameraSpeedLimit"], 70)

  def test_observer_does_not_publish(self):
    tree = ast.parse((Path(__file__).parent / "observe.py").read_text(encoding="utf-8"))
    self.assertFalse(any(isinstance(x, ast.Attribute) and x.attr in
                         ("send", "sendto", "sendall", "PubMaster", "publish") for x in ast.walk(tree)))
