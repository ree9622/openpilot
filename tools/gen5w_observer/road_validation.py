"""Offline signal quality review only. Never publish any signal or vehicle command."""
import json
import math
from collections import Counter
from road_matrix import evaluate, summarize


class DirectionHistory:
  def __init__(self):
    self.last_frame = None
    self.heading = None
    self.rejected = True

  def accept(self, now, frame, heading):
    if not all(math.isfinite(v) for v in (now,frame,heading)) or not 0 <= heading < 360 or frame > now:
      self.rejected = True
      return False
    if self.last_frame is None or frame > self.last_frame:
      self.last_frame = frame
      self.heading = heading
      self.rejected = frame < now
    elif frame < self.last_frame or abs((heading - self.heading + 180) % 360 - 180) > 35:
      self.rejected = True
    return not self.rejected


def check_point(lateral, accuracy, half_width=4.0):
  # Diagnostic corridor only. Lack of a height or road identifier remains ambiguous.
  return (math.isfinite(lateral) and math.isfinite(accuracy) and
          0 < accuracy <= 8 and abs(lateral) + accuracy <= half_width)


def filtered_rows(rows, half_width=4.0):
  after = []
  history = None
  reasons = Counter()
  for row in rows:
    if row["elapsed"] == 0:
      history = DirectionHistory()
    fresh_direction = history.accept(row["elapsed"], row["last_guidance"], row["fix_heading"])
    corridor = check_point(row["point_lateral"], row["fix_accuracy"], half_width)
    if row["live"] and not fresh_direction:
      reasons["direction"] += 1
    if row["supplement"] and not corridor:
      reasons["corridor"] += 1
    after.append(dict(row, live=row["live"] and fresh_direction,
                      live_control_candidate=row["live_control_candidate"] and fresh_direction,
                      supplement=row["supplement"] and corridor))
  return after, reasons


def compare(rows, half_width=4.0):
  after, reasons = filtered_rows(rows, half_width)
  return {"before":summarize(rows), "after":summarize(after), "filtered":dict(reasons)}


if __name__ == "__main__":
  rows = evaluate()
  result = compare(rows)
  result["width_sensitivity"] = {str(w): compare(rows,w)["after"]["results"]["total"]["supplement"]
                                 for w in (3,4,6,9)}
  print(json.dumps(result,ensure_ascii=False,indent=2))
