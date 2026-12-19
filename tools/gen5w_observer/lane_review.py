"""Offline C2 log review. Never infer permission to change lanes."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

from drive_health import read_segment


def geometry(model, side):
  idx = 0 if side == "left" else 1
  outer, inner, sign = (0, 1, -1) if idx == 0 else (3, 2, 1)
  try:
    probs = [model.laneLineProbs[i] for i in (outer, inner)]
    if not all(.65 <= p <= 1 for p in probs) or not 0 <= model.roadEdgeStds[idx] <= .5:
      return "uncertain"
    lines = [model.laneLines[inner], model.laneLines[outer], model.roadEdges[idx]]
    for i in (0, 3, 6):
      x = [line.x[i] for line in lines]
      a, b, edge = [sign*line.y[i] for line in lines]
      if not all(math.isfinite(n) for n in [a, b, edge]+x) or max(x)-min(x) > 2 or not 0 < a < 4:
        return "uncertain"
      if edge-a < 2.6:
        return "edge_near"
      if not 2.6 <= b-a <= 5:
        return "width_uncertain"
  except (IndexError, AttributeError, TypeError):
    return "uncertain"
  return "no_geometry_flag"


class Review:
  def __init__(self):
    self.bsm = False
    self.car = None
    self.held = {"left": -1, "right": -1}
    self.time = -1

  def ingest(self, event):
    t = event.logMonoTime
    key = event.which()
    if t < self.time:
      self.__init__()
    self.time = t
    if key == "carParams":
      self.bsm = event.valid and event.carParams.enableBsm
    elif key == "carState":
      c = event.carState
      self.car = (t, c.leftBlinker, c.rightBlinker) if event.valid and c.canValid else None
      if self.car:
        for side in self.held:
          if getattr(c, side+"Blindspot"):
            self.held[side] = t + 500_000_000
    elif key == "modelV2":
      if not self.car or t-self.car[0] > 150_000_000 or not event.valid:
        return ["missing_or_stale"]
      _, left, right = self.car
      if left == right:
        return []
      side = "left" if left else "right"
      flags = [geometry(event.modelV2, side)]
      if t <= self.held[side]:
        flags.append("blindspot_or_hold")
      if not self.bsm:
        flags.append("sensor_unverified")
      return [side+"_"+flag for flag in flags]
    return []


def analyze(path):
  state = Review()
  counts = Counter()
  for event in read_segment(path):
    counts.update(state.ingest(event))
  return dict(counts)


if __name__ == "__main__":
  print(json.dumps([analyze(Path(p)) for p in sys.argv[1:]], indent=2))
