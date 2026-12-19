import hashlib
import hmac
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import auto_update
import direct
from drive_report import evaluate, write_report
from field_build import build


def fixtures():
  rows=[]
  for i in range(4):
    for offset in range(4):
      g={"status":"no_candidate"} if i%2 else dict(status="unknown_road_or_direction",
        alignment="along",nearby_layers=["ground"],candidate_types=["speed"])
      rows.append(dict(elapsed_ms=i*5000+offset*500,gps=g))
  rows.append(dict(elapsed_ms=20000,gps={"status":"ambiguous"}))
  return rows+[{"summary":{}}]


class DirectTests(unittest.TestCase):
  def test_truth(self):
    result=evaluate(fixtures())
    self.assertIsNone(result["false_positives"])
    self.assertIsNone(result["false_negatives"])
    result=evaluate(fixtures(), {"0":True,"5":True,"10":False,"15":False,"20":True})
    for k in ("tp","fn","fp","tn","held"):
      self.assertEqual(result["counts"][k],1)
    self.assertEqual(result["judged"],4)
    with self.assertRaises(ValueError):
      evaluate(fixtures(),{"1":True})
    with self.assertRaises(ValueError):
      evaluate(fixtures(),{"0":"no"})

  def test_report(self):
    with tempfile.TemporaryDirectory() as folder:
      target=Path(folder)/"trip.jsonl"
      target.write_text("\n".join(json.dumps(r) for r in fixtures()),encoding="ascii")
      write_report(target)
      self.assertIn("미검증",target.with_suffix(".report.md").read_text(encoding="utf8"))
      write_report(target,{"0":False,"5":True})
      self.assertIn("오탐 1 · 미탐 1",target.with_suffix(".report.md").read_text(encoding="utf8"))

  def test_reject_invalid_source(self):
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp)
      (root/"field.db").write_bytes(b"original")
      meta={"sha":auto_update.digest(root/"field.db"),"road_date":"2026-01-01",
            "road_key":"DF_1/0","camera_sha":"test"}
      (root/"catalog.json").write_text(json.dumps(meta),encoding="utf8")
      with patch.object(auto_update,"road_source",return_value=("2025-12-31","DF_2/0")):
        with self.assertRaises(ValueError):
          auto_update.refresh(root)
      self.assertEqual(auto_update.current(root)[0],meta)

  def test_direct(self):
    with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as server, \
         socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
      root=Path(folder)
      master=b"a"*64
      (root/"pair.key").write_bytes(master)
      (root/"enabled").touch()
      source=root/"test.csv"
      source.write_text("시도명,위도,경도,도로노선방향,도로노선명,제한속도,단속구분,단속구간위치구분\n"
                        "가상,37.001,127,01,테스트로,60,01,\n",encoding="utf8")
      build(source,root/"field.db")
      server.bind(("127.0.0.1",0))
      server.setblocking(False)
      client.connect(server.getsockname())
      client.settimeout(3)
      th=threading.Thread(target=direct.serve,args=(root,server,lambda:lambda:(37.,127.,0.,5),True),daemon=True)
      th.start()
      def send(key,body):
        msg=body+hmac.new(key,body,hashlib.sha256).digest()
        client.send(msg)
        return msg
      try:
        send(b"wrong",b"find "+b"0"*32)
        send(master,b"find "+b"f"*32)
        offer=client.recv(104)
        self.assertEqual(offer[:38],b"offer "+b"f"*32)
        self.assertEqual(offer[-32:],direct.tag(master,offer[:-32]))
        key=direct.tag(master,b"session "+offer[:-32]).hex().encode()
        def obs(data):
          return ("obs1 %d %s"%(int(time.time()*1000),data)).encode()
        hello=send(key,obs("1 ready"))
        self.assertEqual(client.recv(33),direct.tag(key,b"ack "+hello))
        send(key,obs("2 aa ev=4 aa_side=1 aa_d=240"))
        send(key,obs("3 scc_raw navivalidity=1 nextcamspdlimit=60 nextcamdist=150"))
        send(key,b"end")
        th.join(3)
        self.assertFalse(th.is_alive())
        path=next((root/"records").glob("*.jsonl"))
        rows=[json.loads(x) for x in path.read_text().splitlines()]
        summary=rows[-1]["summary"]
        self.assertEqual([summary[k] for k in ("connected","turns","factory")],[1,1,1])
        self.assertTrue(path.with_suffix(".report.md").exists())
        self.assertNotIn("latitude",str(rows))
      finally:
        (root/"enabled").unlink()
        th.join(2)
