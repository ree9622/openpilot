"""Requires pycapnp in the local test environment, not on the vehicle."""
import bz2
import tempfile
from pathlib import Path
import sys
import unittest
from drive_health import Health, analyze, proc_snapshot
from types import SimpleNamespace as Obj

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
  from cereal import log
except ModuleNotFoundError as e:
  if e.name != "capnp":
    raise
  log = None


class TestHealth(unittest.TestCase):
  def test_proc_sample(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / "99"
      path.mkdir()
      fields = ["S"] + ["0"]*19
      fields[11], fields[12], fields[19] = "150", "50", "400"
      (path/"stat").write_text("99 (test) name) " + " ".join(fields))
      (path/"cmdline").write_bytes(b"selfdrive.controls.controlsd\0private")
      proc, = proc_snapshot(Path(folder), 100)
      self.assertEqual((proc.cpuUser,proc.cpuSystem,proc.startTime), (1.5,.5,400))
      self.assertEqual(proc.name,"test) name")
      self.assertEqual(proc.cmdline, ["selfdrive.controls.controlsd"])
      health = Health()
      health.process(1,[proc])
      health.process(2,[proc])
      self.assertEqual(health.result()["by_cpu_seconds"][0]["process"],"controlsd")

  def test_pid_reuse_and_gap(self):
    health = Health()
    for t, start, work in [(0, 1, 1), (2, 1, 2), (4, 3, 12), (40, 3, 40)]:
      health.process(t, [Obj(name="controlsd", pid=10, startTime=start, cpuUser=work, cpuSystem=0)])
    self.assertEqual(health.result()["by_cpu_seconds"][0]["mean_one_core_percent_per_instance"], 50)

  @unittest.skipIf(log is None, "install pycapnp to run the binary log integration test")
  def test_real_schema(self):
    with tempfile.TemporaryDirectory() as folder:
      path = Path(folder) / "rlog.bz2"
      def event(t, **kwargs):
        return log.Event.new_message(logMonoTime=int(t*1e9), valid=True, **kwargs).to_bytes()
      def process(t, cpu):
        return event(t, procLog={"procs":[dict(pid=5, name="modeld", startTime=0, cpuUser=cpu, cpuSystem=1,
                                               cmdline=["sensitive-input"])]})
      with bz2.open(path, "wb") as f:
        f.write(process(1, 2))
        f.write(event(1.1, deviceState={"cpuUsagePercent":[80, 60, 60, 80, 100]}))
        f.write(event(1.2, controlsState={"enabled":True, "vCruise":75}))
        f.write(event(1.3, controlsState={"enabled":True, "vCruise":70}))
        f.write(event(1.4, controlsState={"enabled":False}))
        f.write(event(1.41, carEvents=[{"name":"buttonCancel", "userDisable":True}]))
        f.write(process(3, 3.5))
        f.write(event(4, controlsState={"enabled":True, "vCruise":80}))
        f.write(event(4.1, controlsState={"enabled":False}))
      result = analyze([path])
      self.assertEqual(result["peak_mean_core_percent"], 70)
      self.assertEqual(result["cpu_seconds_around_peak"], {"modeld":1.5})
      self.assertEqual(result["by_cpu_seconds"][0]["mean_one_core_percent_per_instance"], 75)
      self.assertEqual(result["nearby_disable_events"], {"buttonCancel":1,"unknown":1})
      self.assertEqual(result["transitions"], {"disengaged":2,"set_speed_down":1})
      self.assertNotIn("sensitive-input", str(result))
