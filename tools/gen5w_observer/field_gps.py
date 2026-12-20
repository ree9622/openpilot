"""Read-only Comma Two diagnostics. No position, route or wall clock in output."""
import argparse
import json
import math
import os
import sqlite3
import time
from collections import Counter
from pathlib import Path


def sample(msg, boot_ns, utc_ms):
  gps = msg.gpsLocationExternal
  if not msg.valid or not gps.flags & 1:
    return "no_fix"
  if not 0 <= boot_ns-msg.logMonoTime <= 1500000000 or not -500 <= utc_ms-gps.timestamp <= 2000:
    return "stale"
  values = (gps.latitude, gps.longitude, gps.accuracy, gps.bearingDeg, gps.bearingAccuracyDeg, gps.speed)
  if not all(map(math.isfinite, values)):
    return "invalid"
  lat, lon, acc, heading, err, speed = values
  if not (32 <= lat <= 39 and 124 <= lon <= 132 and 0 < acc <= 15):
    return "poor_position"
  if not 2 <= speed <= 70:
    return "stationary_or_speed_invalid"
  if not (-180 <= heading <= 360 and 0 < err <= 15):
    return "poor_heading"
  return lat, lon, heading % 360, acc


def context_gate(road, direction, level, camera_road, camera_direction, camera_level):
  if road and camera_road and road != camera_road:
    return "other_road"
  if direction in (1, 2) and camera_direction in (1, 2) and direction != camera_direction:
    return "opposite"
  levels = ("ground", "elevated", "underpass", "bridge", "tunnel")
  if level in levels and camera_level in levels and level != camera_level:
    return "other_level"
  if not road or not camera_road or direction not in (1, 2) or camera_direction not in (1, 2, 3):
    return "unknown_road_or_direction"
  if level not in levels or camera_level not in levels:
    return "unknown_level"
  return "consistent"


class FieldIndex:
  def __init__(self, path):
    self.db = sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)
    if self.db.execute("PRAGMA user_version").fetchone()[0] != 2:
      raise ValueError("wrong index version")

    fields = {c[1] for c in self.db.execute("pragma table_info(cameras)")}
    self.extra = "heading,evidence,layers" if {"heading","evidence","layers"} <= fields else "NULL,NULL,NULL"

  def lookup(self, fix, context=(None, None, None)):
    if isinstance(fix, str):
      return {"status": fix}
    lat, lon, bearing, acc = fix
    a = math.radians(bearing)
    hits = []
    rejected = Counter()
    rows = self.db.execute("SELECT lat,lon,road,dir,level,kind,section,lim,"+self.extra+" FROM cameras "
                           "WHERE cell BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
                           (int(lat*100)-1, int(lat*100)+1, lon-.008, lon+.008))
    for y, x, road, direction, level, kind, section, limit, heading, evidence, layers in rows:
      n, e = (y-lat)*111195, (x-lon)*111195*math.cos(math.radians(lat))
      ahead = n*math.cos(a)+e*math.sin(a)
      across = abs(e*math.cos(a)-n*math.sin(a))
      if not max(10, acc) < ahead <= 600 or across > 16:
        continue
      status = context_gate(*context, road, direction, level)
      if status in ("other_road", "opposite", "other_level"):
        rejected[status] += 1
        continue
      alignment = "unresolved"
      if heading is not None and evidence and direction in (1, 2):
        delta = abs((heading-bearing+180) % 360-180)
        alignment = "along" if delta <= 30 else "against" if delta >= 150 else "crossing"
        if alignment != "along":
          status = "direction_conflict"
      elif direction == 3:
        alignment = "bidirectional"
      hits.append((status, kind, section, limit, ahead, alignment, evidence, layers))
    if len(hits) != 1:
      return {"status": "ambiguous" if hits else "no_candidate", "count": len(hits),
              "excluded": dict(rejected)}
    status, kind, section, limit, ahead, alignment, evidence, layers = hits[0]
    result = {"status": status, "alignment": alignment, "named_ends": evidence or 0,
              "nearby_layers": layers.split("+") if layers else [], "candidate_types": kind.split("+"), "section": section,
              "range_bucket_m": int(ahead//50)*50, "excluded": dict(rejected)}
    if status == "consistent" and limit and ("speed" in kind.split("+") or section in ("start", "end")):
      result["reference_kph"] = limit
    return result


def source():
  from cereal import messaging
  from common.clock import sec_since_boot
  from trip_health import Monitor
  monitor = Monitor(messaging, sec_since_boot)
  sock = messaging.sub_sock("gpsLocationExternal", conflate=True)

  def read():
    msg = messaging.recv_one_or_none(sock)
    if msg is None:
      return "no_message"
    return sample(msg, int(sec_since_boot()*1e9), int(time.time()*1000))
  try:
    from delay_review import Capture
    read.capture = Capture(messaging,sec_since_boot)
  except Exception:
    read.capture = None
  from stop_review import StopCapture
  read.stop_capture = StopCapture(messaging,sec_since_boot)
  read.monitor = monitor
  return read


def record(index, read, emit, seconds, poll=None, stopped=None):
  counts = Counter()
  start = time.monotonic()
  next_tick = start
  monitor = getattr(read,"monitor",None)
  capture = getattr(read,'capture',None)
  tracking = []
  slow = []
  stop_capture = getattr(read,"stop_capture",None)
  origin = None
  next_disk = start
  first = True
  while time.monotonic()-start < seconds and not (stopped and stopped()):
    now = time.monotonic()
    if poll:
      for turn in poll():
        emit(dict(turn=turn, elapsed_ms=int((now-start)*1000)))
        counts[turn["maneuver"] if turn["maneuver"] in ("connected","factory","gap","resumed") else "turns"] += 1
    if stop_capture:
      try:
        sample_stop = stop_capture.sample(now-start)
        if sample_stop is not None:
          slow.append(sample_stop)
      except Exception:
        slow.append(None)
    if capture:
      point=capture.sample()
      if point and len(point)==7:
        point.append(round((now-start)*1000))
      if point is not None or not tracking or tracking[-1] is not None:
        tracking.append(point)
    if now >= next_tick:
      tick = time.monotonic()
      fix = read()
      result = index.lookup(fix)
      extra = {}
      if slow:
        extra["slow"],slow=slow,[]
      if tracking:
        extra['tracking'],tracking=tracking,[]
      if not isinstance(fix,str):
        if origin is None:
          origin = fix[:2]
        # Absolute coordinates never leave this function.
        east = (fix[1]-origin[1])*111195*math.cos(math.radians(origin[0]))
        north = (fix[0]-origin[0])*111195
        extra["xy"] = [round(east),round(north)]
      if monitor:
        if first:
          from trip_health import settings
          extra["steering"] = settings()
          first = False
        health = monitor.read()
        if now >= next_disk:
          import shutil
          try:
            health["free_gib"] = round(shutil.disk_usage("/data").free/1024**3,3)
          except OSError:
            pass
          next_disk = now + 10
        health["observer_ms"] = round((time.monotonic()-tick)*1000,3)
        extra["health"] = health
      counts[result["status"]] += 1
      if result.get("alignment") in ("along", "against", "crossing"):
        counts["heading_"+result["alignment"]] += 1
      if len(result.get("nearby_layers", ())) > 1:
        counts["mixed_layers"] += 1
      emit(dict(elapsed_ms=int((now-start)*1000), gps=result, **extra))
      next_tick = now + .5
    time.sleep(.05 if poll or capture else .1)
  if slow:
    emit(dict(elapsed_ms=min(1800000,int((time.monotonic()-start)*1000)),slow=slow))
  return dict(counts)


def turn_receiver(pair):
  import socket
  from observe import PORT, Receiver, pairing
  from turn_feed import convert
  address, key = pairing(pair)
  receiver = Receiver(key)
  sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  sock.bind((address, PORT))
  sock.setblocking(False)

  from bridge_receiver import acknowledge
  owner = None

  def poll():
    nonlocal owner
    for _ in range(8):
      try:
        data, peer = sock.recvfrom(513)
      except BlockingIOError:
        break
      if owner is not None and peer != owner:
        continue
      now = int(time.time()*1000)
      event = receiver.parse(data, now)
      if event is None and receiver.last == 1:
        # A lost first acknowledgement may cause the same sender to retry.
        event = Receiver(key).parse(data, now)
      if event and event["kind"] == "ready" and event["seq"] == 1 and not event["fields"]:
        acknowledge(sock, peer, key, data)
        if owner is None:
          owner = peer
          yield {"maneuver": "connected"}
        continue
      if event:
        turn = convert(event)
        if turn:
          yield turn
  poll.close = sock.close
  return poll


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument("--seconds", type=int, default=900)
  parser.add_argument("--db", default="field.db")
  parser.add_argument("--pair")
  parser.add_argument("--out", required=True)
  args = parser.parse_args()
  if not 1 <= args.seconds <= 1800:
    parser.error("seconds must be 1..1800")
  os.umask(0o077)
  index = FieldIndex(args.db)
  read = source()
  poll = turn_receiver(args.pair) if args.pair else None
  with open(args.out, "x", encoding="ascii") as output:
    def emit(row):
      print(json.dumps(row, allow_nan=False), file=output, flush=True)
    print("ready", flush=True)
    try:
      counts = record(index, read, emit, args.seconds, poll)
    finally:
      if poll:
        poll.close()
      index.db.close()
    emit({"summary": counts})
    print(json.dumps(counts))
    return 0 if any(k in counts for k in ("stationary_or_speed_invalid", "poor_heading",
               "unknown_road_or_direction", "ambiguous", "no_candidate", "unknown_level", "consistent")) else 2


if __name__ == "__main__":
  raise SystemExit(main())
