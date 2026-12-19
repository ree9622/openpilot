"""Offline radar/vision association experiment. Distances in m, speeds in m/s."""
from dataclasses import dataclass, replace
import math


@dataclass(frozen=True)
class Frame:
  t: float
  track: int
  radar_x: float
  radar_y: float
  radar_speed: float
  vision_x: float
  vision_speed: float
  probability: float
  vision_y: float = 0.0
  age: float = 0.0


class Confirmation:
  def __init__(self):
    self.last = None
    self.count = 0
    self.start = None

  def accept(self, f):
    old = self.last
    self.last = None
    if (not all(math.isfinite(v) for v in vars(f).values()) or f.track < 0 or
        not 0 <= f.age <= .1 or not .4 <= f.probability <= 1 or
        min(f.radar_x, f.vision_x) <= 0 or abs(f.radar_y) > 1.6 or
        abs(f.vision_y - f.radar_y) > 1 or abs(f.radar_speed - f.vision_speed) > 2 or
        abs(f.vision_x - f.radar_x) > max(2, .1 * f.radar_x)):
      self.count, self.start = 0, None
      return False
    stationary = abs(f.radar_speed) < 1
    if old and f.t <= old.t:
      self.count, self.start = 0, None
      return False
    if (not old or old.track != f.track or f.t - old.t > .11 or
        stationary != (abs(old.radar_speed) < 1) or
        abs(f.radar_y - old.radar_y) > .25 or abs(f.radar_x - old.radar_x) > 4):
      self.count, self.start = 0, f.t
    self.last = f
    self.count += 1
    return self.count >= (5 if stationary else 3) and f.t - self.start >= (.2 if stationary else .1) - 1e-8


def scenarios():
  for speed in (0, 12):
    frames = [Frame(i / 20, 8, 32 - i * .3, 0, speed, 32 - i * .3, speed, .85) for i in range(12)]
    yield "steady_" + str(speed), True, frames
    yield "brief_" + str(speed), True, frames[:2]
    yield "interrupted_" + str(speed), False, [
      replace(f, probability=.1 if i % 3 == 2 else .6) for i, f in enumerate(frames)]
    yield "crossing_" + str(speed), False, [replace(f, vision_speed=6) for f in frames]
    yield "adjacent_" + str(speed), False, [replace(f, vision_y=3) for f in frames]
    yield "switch_" + str(speed), False, [replace(f, track=i // 2) for i, f in enumerate(frames)]
    yield "stale_" + str(speed), False, [replace(f, age=.3) for f in frames]
    yield "coincident_" + str(speed), False, frames


def evaluate():
  output = {}
  for name, expected, frames in scenarios():
    state = Confirmation()
    baseline = [f.t for f in frames if f.probability >= .4 and abs(f.radar_x - f.vision_x) <= 4]
    confirmed = [f.t for f in frames if state.accept(f)]
    output[name] = dict(expected=expected, baseline=bool(baseline), confirmed=bool(confirmed),
                        first=confirmed[0] if confirmed else None)
  return output


if __name__ == "__main__":
  import json
  print(json.dumps(evaluate(), indent=2))
