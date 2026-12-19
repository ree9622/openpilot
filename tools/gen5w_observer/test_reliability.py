"""Execute the target functions in isolation from Android, the CAN bus and compiled solvers."""
import ast
import os
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest import TestCase
from unittest.mock import Mock, patch
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2] / "selfdrive"


def definitions(path, names, **env):
  tree = ast.parse((ROOT / path).read_bytes())
  tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
  exec(compile(tree, path, "exec"), env)
  return env


class TestReliability(TestCase):
  def test_plans(self):
    path = "car/hyundai/carcontroller.py"
    check = definitions(path, ["has_plan_sample"])["has_plan_sample"]
    for alive in (True, False):
      for valid in (True, False):
        sm = Obj(alive={"longitudinalPlan":alive}, valid={"longitudinalPlan":valid})
        for x in (0, 1, 12, 13, 33):
          for y in (0, 1, 12, 13, 33):
            plan = Obj(e2eX=[3]*x, stopLine=[4]*y)
            self.assertEqual(check(sm, plan), alive and valid and min(x,y) >= 13)
    lines = (ROOT / path).read_text(encoding="utf8").splitlines()
    accesses = [s for s in lines if "e2eX[12]" in s or "stopLine[12]" in s]
    self.assertEqual(len(accesses), 7)
    for line in accesses:
      self.assertIn("plan_ready and", line.split("plan.e2eX")[0])

  def test_partial_plan_does_not_read_either_array(self):
    tree = ast.parse((ROOT / "car/hyundai/carcontroller.py").read_bytes())
    conditions = [compile(ast.Expression(n.test), "plan", "eval") for n in ast.walk(tree)
                  if isinstance(n, ast.If) and any(isinstance(x, ast.Name) and x.id == "plan_ready"
                                                   for x in ast.walk(n.test))]
    self.assertEqual(len(conditions), 7)
    state = Obj(try_early_stop=True, cruise_gap_set_init=False, try_early_stop_retrieve=True,
                try_early_stop_org_gap=1, e2e_standstill_stat=True)
    for speed in (0, 20, 50):
      for relative in (-5, 1):
        for gap in (1, 2):
          car = Obj(lead_distance=30, lead_objspd=relative, cruiseGapSet=gap, clu_Vanz=speed)
          for condition in conditions:
            # Evaluate the predicate only. Do not invoke an actuator or the branch body.
            eval(condition, {"__builtins__":{}, "self":state, "CS":car, "plan_ready":False,
                             "plan":Obj(e2eX=[], stopLine=[])})

  def test_deleter(self):
    for locked, vanished, wait in ((True, False, 5), (False, True, 5), (False, False, .1)):
      fake = Mock()
      fake.path.isdir.return_value = True
      fake.path.islink.return_value = False
      if vanished:
        fake.listdir.side_effect = FileNotFoundError()
      else:
        fake.listdir.return_value = ["camera.lock"] if locked else []
      event = Mock()
      event.is_set.side_effect = [False, True]
      disk = Mock()
      d = definitions("loggerd/deleter.py", ["deleter_thread"], ROOT="synthetic", os=fake,
                      MIN_BYTES=10, MIN_PERCENT=10, DELETE_LAST=[], get_available_bytes=lambda **kw:1,
                      get_available_percent=lambda **kw:1, listdir_by_creation=lambda path:["segment"],
                      cloudlog=Mock(), shutil=disk)
      d["deleter_thread"](event)
      event.wait.assert_called_once_with(wait)
      self.assertEqual(disk.rmtree.call_count, int(not (locked or vanished)))

  def test_compiler(self):
    for eon, fail, expected in ((True,b"error: cannot allocate memory",[4,2,1]),
                                (False,b"error: out of memory",[4]),(True,b"error: syntax",[4])):
      with tempfile.TemporaryDirectory() as folder:
        commands = []
        def launch(command, **kwargs):
          jobs = int(command[1][2:])
          commands.append(jobs)
          ok = jobs == 1
          return Obj(stdout=[] if ok else [fail], wait=lambda:0 if ok else 1)
        d = definitions("manager/build.py", ["scons_command","compiler_oom","_build_once","build"],
                        Spinner=object, os=os, EON=eon, BASEDIR=folder, CACHE_DIR=Path(folder),
                        subprocess=Obj(Popen=launch,PIPE=subprocess.PIPE,STDOUT=subprocess.STDOUT),
                        timed_task=lambda line:None, statistics=statistics, plan_build=lambda *args:set(),
                        cloudlog=Mock(), add_file_handler=Mock(), exit=lambda n: (_ for _ in ()).throw(SystemExit(n)))
        with patch.dict(os.environ, {"CI":"1"}), patch("os.cpu_count",return_value=5):
          if len(expected) > 1:
            d["build"](Mock())
          else:
            with self.assertRaises(SystemExit):
              d["build"](Mock())
        self.assertEqual(commands,expected)

  def test_queued_location(self):
    check = definitions("navi/navi_safety.py", ["fresh_location"])["fresh_location"]
    for source, received, expected in [(5, 10, False), (8, 10, False), (9, 10, True),
                                       (11, 10, False), (9, 7, False), (0, 10, False)]:
      sm = Obj(valid={"gps":True}, rcv_time={"gps":received}, logMonoTime={"gps":source*10**9})
      self.assertEqual(check(sm, "gps", 10), expected)

  def test_idle_database(self):
    calls = []
    class Done(Exception):
      pass
    def wait(n):
      calls.append(n)
      raise Done
    # Exercise the actual empty-grid branch, without loading the device publisher.
    tree = ast.parse((ROOT / "navi/navi_safety.py").read_bytes())
    loop = next(n for n in tree.body if getattr(n, "name", "") == "main")
    loop = next(n for n in loop.body if isinstance(n, ast.While))
    env = dict(grid={}, previous=(), EMPTY=(), sec_since_boot=lambda:2, next_check=7, time=Obj(sleep=wait))
    with self.assertRaises(Done):
      exec(compile(ast.Module(body=[loop], type_ignores=[]), "idle", "exec"), env)
    self.assertEqual(calls, [5])

  def test_reader_reuse(self):
    for path in ("controls/controlsd", "controls/lib/longcontrol", "controls/lib/lateral_planner",
                 "car/hyundai/navicontrol", "car/hyundai/carstate", "controls/lib/longitudinal_mpc_lib/long_mpc"):
      tree = ast.parse((ROOT / (path+".py")).read_bytes())
      for f in ast.walk(tree):
        if isinstance(f, ast.FunctionDef) and f.name in ("update","update_events"):
          self.assertFalse(any(isinstance(n,ast.Name) and n.id == "Params" for n in ast.walk(f)), path)
