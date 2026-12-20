"""Read-only OPKR C2 observations. No publishers, tuning writes or vehicle identifiers."""
import math
from pathlib import Path

METHODS = ("비례·적분·미분", "증분형 역동역학", "선형 이차 조절", "토크", "혼합", "각도")
SETTINGS = {"LateralControlMethod": ("method_setting", 1), "OpkrSteerAngleCorrection": ("angle_adjust_deg", .1),
            "SteerActuatorDelayAdj": ("actuator_s", .01),
            "SteerRatioAdj": ("base_ratio", .01), "SteerRatioMaxAdj": ("max_ratio", .01),
            "OpkrLiveSteerRatio": ("live_ratio_enabled", 1),
            "StoppingDist": ("stop_distance_m", .1), "StoppingDistAdj": ("stop_adj", 1)}
CHANNELS = ("carState", "liveParameters", "liveCalibration", "controlsState",
            "deviceState", "modelV2")


def settings(folder=Path("/data/params/d")):
  values = {}
  for key, (field, scale) in SETTINGS.items():
    try:
      with (folder/key).open("rb") as stream:
        raw = stream.read(13)
      if len(raw) <= 12 and raw.strip().lstrip(b"-").isdigit():
        values[field] = round(int(raw)*scale, 4)
    except (OSError, ValueError):
      pass
  return values


def collect(name, obj):
  out = {}
  def add(field, value, factor=1):
    if value is not None and math.isfinite(value):
      out[field] = round(value*factor, 3)
  if name == "carState":
    add("wheel_deg", obj.steeringAngleDeg)
    add("speed_kph", obj.vEgo, 3.6)
    cruise = getattr(obj, "cruiseState", None)
    if getattr(cruise, "enabled", False) and 1 <= getattr(cruise, "speed", 0)*3.6 <= 200:
      add("set_kph", cruise.speed, 3.6)
    out["driver_steering"] = bool(obj.steeringPressed)
    add("accel",getattr(obj,"aEgo",None))
    if hasattr(obj,"brakePressed") and hasattr(obj,"gasPressed"):
      out.update(brake=bool(obj.brakePressed),gas=bool(obj.gasPressed))
    if hasattr(obj,"leftBlinker") and hasattr(obj,"rightBlinker"):
      out["blinker"] = bool(obj.leftBlinker or obj.rightBlinker)
  elif name == "liveParameters":
    out["learned_valid"] = bool(obj.valid)
    add("offset_deg", obj.angleOffsetDeg)
    add("mean_offset_deg", obj.angleOffsetAverageDeg)
    add("learned_ratio", obj.steerRatio)
    add("stiffness", obj.stiffnessFactor)
  elif name == "liveCalibration":
    add("cal_status", obj.calStatus)
    add("cal_percent", obj.calPerc)
    for key, value in zip(("roll_deg","pitch_deg","yaw_deg"),obj.rpyCalib):
      add(key, value, 180/math.pi)
  elif name == "controlsState":
    from trip_events import HINTS
    if hasattr(obj, "enabled"):
      out["assist_enabled"] = bool(obj.enabled)
    hint = str(getattr(obj,"alertType","")).partition("/")[0]
    if hint in HINTS:
      out["hint"] = hint
    add("applied_ratio", obj.steerRatio)
    add("lag_ms", obj.cumLagMs)
    method = getattr(obj, "lateralControlMethod", None)
    if type(method) is int and 0 <= method < len(METHODS):
      out["method"] = method
    try:
      state = obj.lateralControlState
      out["active"] = bool(obj.active and getattr(state,state.which()).active)
    except (AttributeError, ValueError):
      pass
  elif name == "deviceState":
    for key, temps in (("cpu_c",obj.cpuTempC),("gpu_c",obj.gpuTempC)):
      valid = [x for x in temps if math.isfinite(x) and 0 < x < 160]
      if valid:
        add(key, max(valid))
    if 0 <= obj.freeSpacePercent <= 100:
      add("free_percent", obj.freeSpacePercent)
    status = str(obj.thermalStatus)
    if status in ("green","yellow","red","danger"):
      out["thermal"] = status
  elif name == "modelV2":
    from trip_review import lane_measurement
    out.update(lane_measurement(obj))
    if obj.modelExecutionTime > 0:
      add("inference_ms", obj.modelExecutionTime, 1000)
    if 0 <= obj.frameDropPerc <= 100:
      add("drop_percent", obj.frameDropPerc)
  return out


class Monitor:
  def __init__(self, messaging, clock):
    self.sockets = {}
    self.failed = 0
    self.messaging, self.clock = messaging, clock
    for channel in CHANNELS:
      try:
        self.sockets[channel] = messaging.sub_sock(channel, conflate=True)
      except Exception:
        self.failed += 1

  def read(self):
    data = {}
    failures = self.failed
    for name, sock in self.sockets.items():
      try:
        event = self.messaging.recv_one_or_none(sock)
        if event is None or not event.valid:
          continue
        if not 0 <= self.clock()-event.logMonoTime/1e9 <= (2 if name=="deviceState" else 1):
          continue
        data.update(collect(name,getattr(event,name)))
      except Exception:
        failures += 1
    if failures:
      data["read_failures"] = failures
    return data


def stats(values):
  data = sorted(values)
  return dict(n=len(data),low=data[0],high=data[-1],mean=round(sum(data)/len(data),3),
              p95=data[math.ceil(.95*len(data))-1]) if data else None


def summary(rows):
  config = next((r["steering"] for r in rows if "steering" in r),{})
  samples = [r["health"] for r in rows if r.get("health")]
  result = {}
  for field in ("accel","lane_cm","wheel_deg","speed_kph","set_kph","offset_deg","mean_offset_deg","learned_ratio",
                "applied_ratio","roll_deg","pitch_deg","yaw_deg","cpu_c","gpu_c","free_percent",
                "free_gib","inference_ms","lag_ms","drop_percent","observer_ms"):
    result[field] = stats([s[field] for s in samples if type(s.get(field)) in (int,float) and math.isfinite(s[field])])
  flags = {}
  def flag(name, condition):
    if condition:
      flags[name] = flags.get(name,0)+1
  flag("ratio_range", "base_ratio" in config and "max_ratio" in config and
       (config["base_ratio"] <= 0 or config["max_ratio"] < config["base_ratio"]))
  flag("delay_negative",config.get("actuator_s",0)<0)
  for s in samples:
    flag("offset_range", any(abs(s.get(key,0))>=10 for key in ("offset_deg","mean_offset_deg")))
    flag("cal_invalid",s.get("cal_status")==2)
    flag("learned_invalid",s.get("learned_valid") is False)
    flag("thermal_warning",s.get("thermal") in ("red","danger"))
    flag("low_storage",s.get("free_percent",100)<=2)
    flag("over_frame",s.get("inference_ms",0)>50)
  cal = next((s for s in reversed(samples) if "cal_status" in s),{})
  methods = sorted({s.get("method") for s in samples if type(s.get("method")) is int and 0<=s["method"]<len(METHODS)})
  return dict(methods=[METHODS[i] for i in methods],config=config, samples=len(samples), metrics=result, flags=flags,
              calibration=cal.get("cal_status"), progress=cal.get("cal_percent"))


def render(rows, report):
  import json
  points = []
  for row in rows:
    if "gps" not in row:
      continue
    h = row.get("health", {})
    point = {"t":row["elapsed_ms"]/1000, "xy":row.get("xy"),
             "gps":row["gps"].get("status")}
    for key in report["health"]["metrics"]:
      if type(h.get(key)) in (int,float) and math.isfinite(h[key]):
        point[key] = h[key]
    points.append(point)
  payload = json.dumps(dict(points=points,report=report),ensure_ascii=True,allow_nan=False)
  template = Path(__file__).with_name("trip_view.html").read_text(encoding="utf8")
  return template.replace("__DATA__", payload.replace("<","\\u003c"))
