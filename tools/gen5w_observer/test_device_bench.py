from pathlib import Path
import struct
import tempfile
import unittest
from device_bench import compare, guard


class BenchTests(unittest.TestCase):
  def test_stop(self):
    state=dict(eon="yes",abi="arm64-v8a",onroad="0",api="23",battery_tenths_c=280)
    guard(state)
    for field,value in (("eon","no"),("abi","x86_64"),("api","21"),("onroad","unknown"),
                        ("onroad","1"),("battery_tenths_c",420)):
      with self.assertRaises(ValueError):
        guard(dict(state,**{field:value}))

  def test_reject_invalid(self):
    with tempfile.TemporaryDirectory() as tmp:
      ref=Path(tmp)/"ref"
      result=Path(tmp)/"result"
      ref.write_bytes(struct.pack("<f",1)*82560)
      self.assertEqual(compare(ref,ref),0)
      for data in (b"",bytes(330240),struct.pack("<f",float("nan"))*82560):
        result.write_bytes(data)
        with self.assertRaises(ValueError):
          compare(ref,result)
