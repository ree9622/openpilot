from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from test_health import log
from lane_review import analyze, Review


def event(name, ms, **fields):
  return log.Event.new_message(logMonoTime=ms*1000000, valid=True, **{name: fields})


def model(ms, edge=-5.8):
  def line(y):
    return dict(x=list(range(7)), y=[float(y)]*7)
  return event("modelV2", ms, laneLines=list(map(line, [-5.4,-1.8,1.8,5.4])),
               laneLineProbs=[.9]*4, roadEdges=[line(edge), line(5.8)], roadEdgeStds=[.2,.2])


@unittest.skipUnless(log, "requires pycapnp")
class LaneTests(unittest.TestCase):
  def test_segment(self):
    items = [event("carParams", 0, enableBsm=True),
             event("carState", 10, canValid=True, leftBlinker=True, leftBlindspot=True), model(20, -3),
             event("carState", 100, canValid=True, leftBlinker=True), model(110), model(300),
             event("carState", 600, canValid=True, leftBlinker=True), model(610),
             event("carState", 700, canValid=True, rightBlinker=True), model(710)]
    with TemporaryDirectory() as folder:
      p = Path(folder)/"segment"
      p.write_bytes(b"".join(e.to_bytes() for e in items))
      self.assertEqual(analyze(p), {"left_edge_near":1, "left_blindspot_or_hold":2,
                                    "left_no_geometry_flag":2, "missing_or_stale":1, "right_no_geometry_flag":1})

  def test_unknown(self):
    state = Review()
    state.ingest(event("carState", 5, canValid=True, rightBlinker=True))
    self.assertEqual(state.ingest(event("modelV2", 10)), ["right_uncertain", "right_sensor_unverified"])
    self.assertEqual(state.ingest(model(1)), ["missing_or_stale"])
