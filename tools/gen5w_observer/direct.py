"""Opt-in C2 receiver. No car commands, location output or route uploads."""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import time
from pathlib import Path

from bridge_receiver import acknowledge
from field_gps import FieldIndex, record, source
from observe import Receiver, local_ip
from turn_feed import convert

ROOT = Path("/data/c2-observer")
PORT = 39743


def tag(key, body):
  return hmac.new(key, body, hashlib.sha256).digest()


class Link:
  def __init__(self, sock, master):
    self.sock, self.master = sock, master
    self.pending = None
    self.peer = None
    self.done = False
    self.last_seen = 0
    self.next_offer = 0
    self.gap = False

  def receive(self, packet, peer):
    try:
      local_ip(peer[0])
    except ValueError:
      return
    now = time.monotonic()
    if not self.peer and len(packet) == 69 and packet.startswith((b"find ",b"seek ")):
      if now < self.next_offer or not hmac.compare_digest(tag(self.master,packet[:-32]),packet[-32:]):
        return
      self.ack_pulses = packet.startswith(b'seek ')
      self.next_offer = now + .25
      nonce = packet[5:37]
      body = b"offer " + nonce + b" " + secrets.token_hex(16).encode()
      self.pending = peer, tag(self.master,b"session "+body).hex().encode(), now+10
      self.sock.sendto(body+tag(self.master,body), peer)
      return
    stamp = int(time.time()*1000)
    if not self.peer:
      if not self.pending or self.pending[0] != peer or self.pending[2] < now:
        return
      _, key, _ = self.pending
      receiver = Receiver(key)
      event = receiver.parse(packet,stamp)
      if not event or event["seq"] != 1 or event["kind"] != "ready" or event["fields"]:
        return
      self.peer, self.key, self.receiver = peer, key, receiver
      self.last_seen = now
      acknowledge(self.sock,peer,key,packet)
      return {"maneuver":"connected"}
    if self.peer != peer:
      return
    if packet == b"end"+tag(self.key,b"end"):
      self.done = True
      return
    if len(packet)==50 and packet.startswith(b"ping ") and packet[5:18].isdigit() and abs(int(packet[5:18])-stamp)<3000 and hmac.compare_digest(packet[18:],tag(self.key,packet[:18])):
      self.last_seen = now
      if self.ack_pulses:
        acknowledge(self.sock,peer,self.key,packet)
      return
    event = self.receiver.parse(packet,stamp)
    if not event and self.receiver.last == 1:
      retry = Receiver(self.key).parse(packet,stamp)
      if retry and retry["seq"] == 1 and retry["kind"] == "ready" and not retry["fields"]:
        acknowledge(self.sock,peer,self.key,packet)
      return
    if not event:
      return
    self.last_seen = now
    if event["kind"] == "scc_raw":
      fields = event["fields"]
      # Uncalibrated factory codes, never treated as labels or speed commands.
      return dict(maneuver="factory", **{k:fields[k] for k in
                  ("nextcamtype","nextcamdist","nextcamspdlimit","rangecaminfo") if k in fields})
    return convert(event)

  def poll(self):
    if self.peer and not self.gap and time.monotonic()-self.last_seen>22:
      self.gap = True
      yield {"maneuver":"gap"}
    for _ in range(8):
      try:
        data, peer = self.sock.recvfrom(513)
      except BlockingIOError:
        break
      event = self.receive(data,peer)
      if self.gap and time.monotonic()-self.last_seen<=22:
        self.gap = False
        yield {"maneuver":"resumed"}
      if event:
        yield event
        if event["maneuver"]=="connected":
          break
      if self.done:
        break

  def stopped(self):
    return self.done or time.monotonic()-self.last_seen > 35


def serve(root, sock, read_factory=source, one=False):
  while True:
    key = (root/"pair.key").read_bytes().strip()
    if not re.fullmatch(b"[0-9a-f]{64}",key):
      raise ValueError("pairing")
    link = Link(sock,key)
    while not link.peer:
      for _ in link.poll():
        pass
      if not link.peer:
        time.sleep(.15)
      if not (root/"enabled").exists():
        return
    (root/"paired.ok").write_text(secrets.token_hex(16),encoding="ascii")
    output = root/"records"
    output.mkdir(mode=0o700,exist_ok=True)
    if shutil.disk_usage(output).free < 300*1024**2 or sum(p.stat().st_size for p in output.glob("*")) > 100*1024**2:
      raise OSError("diagnostic storage limit")
    index = FieldIndex(root/"field.db")
    path = output/("trip-"+secrets.token_hex(8)+".jsonl")
    try:
      with path.open("x", encoding="ascii") as f:
        def emit(row):
          print(json.dumps(row,allow_nan=False,separators=(",",":") if "tracking" in row or "slow" in row else None),file=f,flush=True)
        emit({"elapsed_ms":0,"turn":{"maneuver":"connected"}})
        counts = record(index,read_factory(),emit,900,link.poll,
                        lambda: link.stopped() or not (root/"enabled").exists() or f.tell()>4000000)
        counts["connected"] = 1
        if link.done:
          counts["end_reason"] = "sender"
        elif link.stopped():
          counts["end_reason"] = "timeout"
        elif not (root/"enabled").exists():
          counts["end_reason"] = "disabled"
        elif f.tell()>4000000:
          counts["end_reason"] = "size"
        else:
          counts["end_reason"] = "duration"
        emit({"summary":counts})
    finally:
      index.db.close()
    from drive_report import write_report
    write_report(path)
    if one:
      return


def main():
  os.umask(0o077)
  try:
    os.nice(10)
  except (AttributeError,OSError):
    pass
  while True:
    if not (ROOT/"enabled").is_file():
      time.sleep(15)
      continue
    try:
      with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(("",PORT))
        sock.setblocking(False)
        (ROOT/"receiver.lock").write_text(str(os.getpid()), encoding="ascii")
        try:
          serve(ROOT,sock)
        finally:
          (ROOT/"receiver.lock").unlink()
    except Exception as exc:
      print("observer unavailable",type(exc).__name__,flush=True)
      time.sleep(20)


if __name__=="__main__":
  main()
