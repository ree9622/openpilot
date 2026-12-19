"""Earlier review candidates only. Keep the original confirmation decision intact."""
from lead_replay import Confirmation, scenarios
from curve_replay import review, experiment


def early_lead(frames):
  state = Confirmation()
  previous = None
  for frame in frames:
    confirmed = state.accept(frame)
    if confirmed:
      return "confirmed"
    if (state.count == 2 and .04 <= frame.t - previous.t <= .075 and
        all(f.probability >= .82 and f.age <= .05 and abs(f.radar_y) <= .6 and
            abs(f.vision_y-f.radar_y) <= .35 and abs(f.radar_x-f.vision_x) <= .75 and
            abs(f.radar_speed-f.vision_speed) <= .8 for f in (previous, frame))):
      return "early_review"
    previous = frame
  return "unknown"


def curve_candidate(v):
  decision = review(v)
  if decision != "low" or v.confidence < .85 or v.camera_age_ms > 100:
    return decision
  # Only blend after all direction, freshness and identity checks.
  mean = (abs(v.map_curvature) + abs(v.camera_curvature)) / 2
  return "review" if v.speed_ms**2 * mean > 2 else decision


def leads():
  result = {"confirmed": dict(fp=0, fn=0), "with_early": dict(fp=0, fn=0)}
  for _, expected, frames in scenarios():
    tracker = Confirmation()
    for key, seen in (("confirmed", any(tracker.accept(f) for f in frames)),
                      ("with_early", early_lead(frames) != "unknown")):
      result[key]["fp"] += int(seen and not expected)
      result[key]["fn"] += int(expected and not seen)
  return result


if __name__ == "__main__":
  print(leads())
  print(experiment(), experiment(curve_candidate))
