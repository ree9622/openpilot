"""Analyze local C2 logs or take a bounded, read-only process sample."""
import argparse
import ast
import bz2
from collections import Counter
import json
import math
import os
import time
from types import SimpleNamespace
from pathlib import Path
import sys


def module_labels():
  # Match only known supervisor modules. Never emit command lines or arguments.
  path = Path(__file__).resolve().parents[2] / "selfdrive/manager/process_config.py"
  tree = ast.parse(path.read_bytes())
  return {n.args[1].value:n.args[0].value for n in ast.walk(tree)
          if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and
          n.func.id in ("PythonProcess", "DaemonProcess") and
          all(isinstance(x, ast.Constant) for x in n.args[:2])}


class Health:
  def __init__(self):
    self.labels = module_labels()
    self.previous = {}
    self.peak_window = {}
    self.peak_at = None
    self.last_proc = None
    self.high_samples = 0
    self.samples = 0
    self.work = Counter()
    self.wall = Counter()
    self.ticks = 0
    self.max_load = None
    self.event_at = -10
    self.events = ()
    self.pending = None
    self.enabled = None
    self.last_control = None
    self.last_speed = None
    self.actions = Counter()
    self.triggers = Counter()

  def process(self, now, procs):
    current = {}
    interval = Counter()
    for p in procs:
      identity = (p.pid, p.startTime)
      name = p.name
      args = getattr(p, "cmdline", ())
      if args:
        name = self.labels.get(args[0], name)
      cpu = p.cpuUser + p.cpuSystem
      if not math.isfinite(cpu) or cpu < 0:
        continue
      current[identity] = (name, now, cpu)
      prev = self.previous.get(identity)
      if prev is None or prev[0] != name:
        continue
      elapsed, delta = now - prev[1], cpu - prev[2]
      if 0 < elapsed <= 6 and delta >= 0:
        self.work[name] += delta
        interval[name] += delta
        self.wall[name] += elapsed
    if self.last_proc is not None and self.peak_at is not None and self.last_proc < self.peak_at <= now:
      self.peak_window = dict((name, round(value,3)) for name, value in interval.most_common(10))
    self.last_proc = now
    self.previous = current
    self.ticks += 1

  def finish_disable(self):
    if self.pending is not None:
      self.triggers.update(self.pending[1] or ("unknown",))
      self.pending = None

  def ingest(self, e):
    now = e.logMonoTime / 1e9
    which = e.which()
    if self.pending and (now < self.pending[0] or now - self.pending[0] > .15):
      self.finish_disable()
    if which == "procLog":
      self.process(now, e.procLog.procs)
    elif which == "deviceState":
      loads = list(e.deviceState.cpuUsagePercent)[:4]
      if len(loads) == 4 and all(0 <= n <= 100 for n in loads):
        load = sum(loads) // 4
        self.samples += 1
        self.high_samples += int(load >= 99)
        if self.max_load is None or load > self.max_load:
          self.max_load, self.peak_at, self.peak_window = load, now, {}
    elif which == "carEvents":
      self.event_at = now
      self.events = tuple(str(x.name) for x in e.carEvents if x.userDisable or x.softDisable or x.immediateDisable)
      if self.pending and self.events:
        self.pending = (self.pending[0], self.events)
        self.finish_disable()
    elif which == "controlsState":
      cs = e.controlsState
      continuous = self.last_control is not None and 0 < now - self.last_control <= .5
      if continuous and self.enabled and not cs.enabled:
        self.actions["disengaged"] += 1
        reasons = self.events if 0 <= now - self.event_at <= 1.2 else ()
        self.finish_disable()
        self.pending = (now, reasons)
      if continuous and self.enabled and cs.enabled and self.last_speed is not None:
        if 0 < cs.vCruise < 255 and 0 < self.last_speed < 255 and abs(cs.vCruise - self.last_speed) >= .5:
          self.actions["set_speed_up" if cs.vCruise > self.last_speed else "set_speed_down"] += 1
      self.enabled, self.last_control, self.last_speed = cs.enabled, now, cs.vCruise

  def result(self):
    self.finish_disable()
    return {"process_snapshots":self.ticks, "peak_mean_core_percent":self.max_load,
            "load_samples":self.samples, "at_least_99_percent":self.high_samples,
            "cpu_seconds_around_peak":self.peak_window,
            "transitions":dict(self.actions), "nearby_disable_events":dict(self.triggers),
            "by_cpu_seconds":[{"process":name, "seconds":round(cpu, 3),
                               "mean_one_core_percent_per_instance":round(100*cpu/self.wall[name], 2)}
                              for name, cpu in self.work.most_common(20)]}


def proc_snapshot(root, ticks):
  # Linux stat field 2 can contain spaces or closing parentheses.
  for directory in root.iterdir():
    if not directory.name.isdigit():
      continue
    try:
      raw = (directory / "stat").read_bytes()
      head, sep, tail = raw.rpartition(b") ")
      fields = tail.split()
      if not sep or len(fields) < 20:
        continue
      name = head.partition(b"(")[2].decode("utf8", "replace")
      with (directory / "cmdline").open("rb") as f:
        first = f.read(128).split(b"\0", 1)[0].decode("utf8", "replace")
      yield SimpleNamespace(pid=int(directory.name), name=name, startTime=int(fields[19]),
                            cpuUser=int(fields[11])/ticks, cpuSystem=int(fields[12])/ticks,
                            cmdline=[first])
    except (OSError, ValueError):
      continue


def sample(seconds):
  root = Path("/proc")
  if not root.is_dir():
    raise SystemExit("requires Linux /proc")
  ticks = os.sysconf("SC_CLK_TCK")
  health = Health()
  end = time.monotonic() + seconds
  while True:
    health.process(time.monotonic(), proc_snapshot(root, ticks))
    remaining = end - time.monotonic()
    if remaining <= 0:
      break
    time.sleep(min(2, remaining))
  result = health.result()
  return {k: result[k] for k in ("process_snapshots", "by_cpu_seconds")}


def read_segment(path):
  sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
  from cereal import log
  with (bz2.open if path.suffix == ".bz2" else open)(path, "rb") as stream:
    limit = 256 * 1024 * 1024
    data = stream.read(limit+1)
    if len(data) > limit:
      raise ValueError("segment too large")
    for event in log.Event.read_multiple_bytes(data):
      yield event


def analyze(paths):
  health = Health()
  for path in paths:
    for event in read_segment(path):
      health.ingest(event)
  return health.result()


if __name__ == "__main__":
  parser = argparse.ArgumentParser()
  parser.add_argument("segments", type=Path, nargs="*")
  parser.add_argument("--sample", type=int, choices=range(2, 121), metavar="SECONDS")
  args = parser.parse_args()
  if bool(args.segments) == bool(args.sample):
    parser.error("choose local log segments or --sample 2..120")
  result = sample(args.sample) if args.sample else analyze(args.segments)
  print(json.dumps(result, ensure_ascii=False, indent=2))
