"""Bounded diagnostic receiver. No messaging publisher or vehicle control interface."""
import argparse
import hashlib
import hmac
import ipaddress
import json
import os
import re
import socket
import time
from collections import Counter
from pathlib import Path

PORT = 39742
FIELDS = set(("speedlimit limitspeed roadlimitspeed cameraspeedlimit warndist distance remaindist "
              "cameradistance traptype cameratype safetysign bargraphlevel turntype direction ev dist").split())
SCC_FIELDS = set(("navivalidity offroutestatus curlinkcntlane curroadclass curlinkclass "
                 "nextcamtype nextcamdist nextcamspdlimit rangecaminfo rangecamdist rangecamspdlimit nextturndist1").split())
AA_FIELDS = FIELDS | set("aa_side aa_angle aa_icon aa_display aa_bar aa_d".split())
SPECIAL = {"scc_invalid": {"navivalidity"}, "scc_raw": SCC_FIELDS, "cluster_turn": {"display_milli","unit_code"}}
KINDS = set(SPECIAL) | {"ready", "warning", "sign", "turn", "aa", "cp", "reroute"}
PARAMS = ("SpeedLimitDecelOff", "StockNaviSpeedEnabled", "OPKRNaviSelect", "OpkrVariableCruise", "CruiseStatemodeSelInit",
          "OpkrSpeedLimitOffset", "OpkrSpeedLimitOffsetOption")


def local_ip(address):
  ip = ipaddress.IPv4Address(address)
  if not (ip.is_loopback or any(ip in ipaddress.ip_network(net) for net in
                                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
    raise ValueError("local network required")
  return str(ip)


def pairing(path):
  address, key = Path(path).read_text(encoding="ascii").splitlines()
  local_ip(address)
  if not re.fullmatch("[a-f0-9]{64}", key):
    raise ValueError("invalid session key")
  return address, key.encode("ascii")


def settings(folder):
  data = {}
  for name in PARAMS:
    try:
      value = (Path(folder) / name).read_bytes().strip()
      if re.fullmatch(rb"-?\d{1,4}", value):
        data[name] = int(value)
    except OSError:
      pass
  return data


class Receiver:
  def __init__(self, key, test=False):
    self.key = key
    self.mode = "test" if test else "obs1"
    self.last = 0

  def parse(self, packet, now_ms):
    if not 32 < len(packet) <= 512:
      return None
    body, tag = packet[:-32], packet[-32:]
    if not hmac.compare_digest(hmac.new(self.key, body, hashlib.sha256).digest(), tag):
      return None
    try:
      mode, ts, seq, kind, *pairs = body.decode("ascii").split()
      ts, seq = int(ts), int(seq)
      if (mode != self.mode or kind not in KINDS or not self.last < seq <= 1000000
          or not -500 <= now_ms - ts <= 2500 or len(pairs) > 12):
        return None
      fields = {}
      for item in pairs:
        name, value = item.split("=")
        if name not in SPECIAL.get(kind, AA_FIELDS if kind == "aa" else FIELDS) or name in fields or not re.fullmatch(r"-?\d{1,6}", value):
          return None
        fields[name] = int(value)
    except ValueError:
      return None
    if kind in SPECIAL and any(n < 0 for n in fields.values()):
      return None
    if kind == "cluster_turn" and (set(fields) != SPECIAL[kind] or fields["unit_code"] > 99):
      return None
    if kind == "scc_invalid" and (not fields or fields.get("navivalidity") == 1):
      return None
    if kind == "scc_raw" and fields.get("navivalidity") != 1:
      return None
    self.last = seq
    return dict(seq=seq, kind=kind, fields=fields, age_ms=now_ms-ts)


def listen(config, output, seconds, on_ready=None):
  address, key = pairing(config)
  receiver = Receiver(key)
  counts = Counter()
  start = time.monotonic()
  with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.bind((address, PORT))
    sock.settimeout(0.5)
    with open(output, "x", encoding="ascii") as stream:
      print(json.dumps({"settings": settings("/data/params/d")}), file=stream, flush=True)
      print("ready", flush=True)
      while time.monotonic() - start < seconds and stream.tell() < 4000000:
        try:
          packet, peer = sock.recvfrom(513)
        except socket.timeout:
          continue
        event = receiver.parse(packet, int(time.time()*1000))
        if event is None:
          counts["rejected"] += 1
          continue
        if on_ready is not None and event["kind"] == "ready" and not event["fields"] and event["seq"]==1:
          on_ready(sock,peer,key,packet)
        counts[event["kind"]] += 1
        event["elapsed_ms"] = int((time.monotonic()-start)*1000)
        print(json.dumps(event, separators=(",", ":")), file=stream, flush=True)
  print(json.dumps(counts, sort_keys=True))
  return 0 if any(counts[k] for k in KINDS - {"ready"}) else 2


def main(on_ready=None):
  p = argparse.ArgumentParser()
  p.add_argument("pair")
  p.add_argument("--new", metavar="RECEIVER_IPV4")
  p.add_argument("--out")
  p.add_argument("--seconds", type=int, default=1800)
  args = p.parse_args()
  if not 1 <= args.seconds <= 1800:
    p.error("1..1800 seconds required")
  if args.new:
    address = local_ip(args.new)
    with os.fdopen(os.open(args.pair, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
      f.write(address + "\n" + os.urandom(32).hex() + "\n")
    pairing(args.pair)
    return 0
  if not args.out:
    p.error("--out required")
  return listen(args.pair, args.out, args.seconds, on_ready)


if __name__ == "__main__":
  raise SystemExit(main())
