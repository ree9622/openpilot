import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace as Obj

from parked_probe import inspect,extract
from parked_check import describe,read_device
from target_lab import builder,make,estimate,T


class Parked(unittest.TestCase):
  def setUp(self):
    temp=TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.root=Path(temp.name)
    self.params=self.root/"params"
    self.params.mkdir()
    (self.params/"IsOnroad").write_bytes(b"0")
    (self.params/"IsOffroad").write_bytes(b"1")

  def test_guard(self):
    (self.params/"IsOnroad").write_bytes(b"1")
    with self.assertRaises(RuntimeError):
      inspect(self.params,self.root,None)
    (self.params/"IsOnroad").unlink()
    with self.assertRaises(RuntimeError):
      inspect(self.params,self.root,None)
    with self.assertRaises(ValueError):
      describe({"error":"offroad"})

  def test_partial(self):
    (self.params/"StoppingDist").write_bytes(b"38")
    (self.params/"RadarDisable").write_bytes(b"unknown")
    (self.params/"CarParams").write_bytes(b"bad")
    payload=inspect(self.params,self.root,None)
    report=describe(payload)
    self.assertIn("3.8",report)
    self.assertIn("원본 · 미확인",report)
    self.assertIsNone(payload["settings"]["RadarDisable"])
    self.assertEqual(extract(Obj(carName="mock")),{"unsupported":True})

  def test_schema(self):
    try:
      import capnp
    except ImportError:
      self.skipTest("capnp unavailable")
    car=capnp.load(str(Path(__file__).resolve().parents[2]/"cereal/car.capnp"))
    obj=car.CarParams.new_message(carName="hyundai",sccBus=2,openpilotLongitudinalControl=True,
                                   carFingerprint="OMIT",vEgoStopping=.8,vEgoStarting=.8,stopAccel=-2)
    (self.params/"CarParamsCache").write_bytes(obj.to_bytes())
    (self.params/"RadarDisable").write_bytes(b"0")
    old=describe(inspect(self.params,self.root,car))
    self.assertIn("원본 · 미확인",old)
    self.assertIn("이전 저장본 · 콤마 종방향 제어 설정",old)
    obj.clear_write_flag()
    obj.openpilotLongitudinalControl=False
    (self.params/"CarParams").write_bytes(obj.to_bytes())
    before={p.name:p.read_bytes() for p in self.params.iterdir()}
    payload=inspect(self.params,self.root,car)
    self.assertEqual(before,{p.name:p.read_bytes() for p in self.params.iterdir()})
    self.assertNotIn("OMIT",json.dumps(payload))
    self.assertIn("불일치",describe(payload))
    self.assertIn("다릅니다",describe(payload))
    self.assertEqual(payload["CarParams"]["vEgoStopping"],.8)

  def test_transport(self):
    (self.root/".ssh").mkdir()
    (self.root/".ssh/c2_legion7_mock").touch()
    with patch("parked_check.subprocess.run",return_value=Obj(stdout=b'{"schema":1}')) as called:
      with self.assertRaises(ValueError):
        read_device("8.8.8.8",self.root)
      called.assert_not_called()
      self.assertEqual(read_device("192.168.1.10",self.root)["schema"],1)
      self.assertIn("StrictHostKeyChecking=yes",called.call_args.args[0])
      self.assertIn(b"guard(PARAMS)",called.call_args.kwargs["input"])

  def test_targets(self):
    cls=builder()
    self.assertEqual(T[6],2.5)
    for a,b,src,up in [(0,None,"lead0",False),(None,0,"lead1",False),(None,None,"cruise",True)]:
      m=make(cls,a,b,3.5,1.45)
      self.assertEqual(m.source,src)
      self.assertEqual(estimate(m)>.8,up)
