"""Accelerated receiver simulation with a synthetic sender and local database."""
import json
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
from unittest.mock import patch

import direct
import field_gps


class Clock:
  ms = 0
  def time(self):
    return 1800000000+self.ms/1000
  def monotonic(self):
    return self.ms/1000
  def sleep(self, seconds):
    self.ms += round(seconds*1000)
    if self.ms>6000000:
      raise RuntimeError("receiver stalled")


class Sender:
  peer = ("192.168.1.3",39744)
  def __init__(self, clock, master, long_gap):
    self.clock, self.master, self.long_gap = clock, master, long_gap
    self.stage = 0
    self.start = clock.ms
    self.next = 10000

  def sendto(self, packet, peer):
    if packet.startswith(b"offer "):
      self.key = direct.tag(self.master,b"session "+packet[:-32]).hex().encode()

  def recvfrom(self, size):
    elapsed = self.clock.ms-self.start
    if self.stage==0:
      body, key = b"find "+secrets.token_hex(16).encode(), self.master
    elif self.stage==1:
      body, key = ("obs1 %d 1 ready"%int(self.clock.time()*1000)).encode(), self.key
    elif elapsed>=self.next:
      self.next+=10000
      if 100000<=elapsed<120000 or (self.long_gap and elapsed>=300000):
        raise BlockingIOError()
      body, key = ("ping %d"%int(self.clock.time()*1000)).encode(), self.key
    else:
      raise BlockingIOError()
    self.stage+=1
    return body+direct.tag(key,body), self.peer


def run(db):
  clock = Clock()
  master = secrets.token_hex(32).encode()
  with tempfile.TemporaryDirectory() as temp, patch.object(direct,"time",clock), patch.object(field_gps,"time",clock):
    root = Path(temp)
    shutil.copyfile(db,root/"field.db")
    (root/"pair.key").write_bytes(master)
    (root/"enabled").touch()
    def read():
      return (37.+clock.ms%900000/10000000,127.,0.,3.)
    summaries = []
    seen = set()
    for i in range(5):
      sender = Sender(clock,master,i==2)
      direct.serve(root,sender,lambda:read,one=True)
      path, = set((root/"records").glob("*.jsonl"))-seen
      seen.add(path)
      rows = [json.loads(s) for s in path.read_text().splitlines()]
      summary = rows[-1]["summary"]
      times = [r["elapsed_ms"] for r in rows if "gps" in r]
      assert times==list(range(0,325500 if i==2 else 900000,500))
      assert summary["gap"]==(2 if i==2 else 1) and summary["resumed"]==1
      assert summary["end_reason"]==("timeout" if i==2 else "duration")
      assert path.with_suffix(".report.html").stat().st_size>5000
      summaries.append(dict(samples=len(times), **summary))
    print(json.dumps(dict(simulated_ms=clock.ms, sessions=summaries)))
    return summaries


if __name__=="__main__":
  run(Path(sys.argv[1]))
