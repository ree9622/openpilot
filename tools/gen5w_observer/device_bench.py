"""Host-side, file-only Android diagnostics. No installation or vehicle interface."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = Path(__file__).resolve().parent
CASES = {"original": "ort latest.onnx input.raw result.bin 2",
         "optimized": "ort fp.onnx input.raw result.bin 2",
         "compact": "ort fp.onnx input.raw result.bin 3 compact",
         "split_cpu": "hybrid cpu input.raw result.bin",
         "split_gpu": "hybrid cl input.raw result.bin"}


def verify_files(root):
  manifest = json.loads((root/"manifest.json").read_text())
  required = {"input.raw","latest.ref","latest.onnx","fp.onnx","policy.onnx","vision.mnn",
              "ort","hybrid","libMNN.so","libMNN_CL.so","libonnxruntime.so","libc++_shared.so"}
  if set(manifest) != required:
    raise ValueError("Unexpected file set")
  for name, digest in manifest.items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
      raise ValueError("File mismatch: "+name)
  return sorted(required-{"latest.ref"})


def compare(reference, output):
  def read(path):
    if path.stat().st_size != 32*2580*4:
      raise ValueError("Incomplete output")
    values = struct.unpack("<82560f",path.read_bytes())
    if not all(map(math.isfinite,values)) or any(not any(values[i:i+2580]) for i in range(0,len(values),2580)):
      raise ValueError("Invalid output")
    return values
  a,b = read(reference),read(output)
  return math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for x in a))


def guard(info):
  if info.get("abi")!="arm64-v8a" or info.get("eon")!="yes" or int(info.get("api","0"))<23:
    raise ValueError("콤마 2 환경을 확인할 수 없습니다.")
  if info.get("onroad")!="0":
    raise ValueError("주행 중이거나 정차 상태를 확인할 수 없습니다.")
  if info.get("battery_tenths_c") is not None and info["battery_tenths_c"] >= 420:
    raise ValueError("배터리 온도가 높아 중단했습니다.")


class Device:
  def __init__(self, adb, serial):
    self.prefix = [adb,"-s",serial]
    self.created = False
    self.folder = "/data/local/tmp/c2bench_"+secrets.token_hex(8)

  def call(self,*args):
    result = subprocess.run(self.prefix+list(args), capture_output=True, timeout=150)
    if result.returncode:
      reason = result.stderr+result.stdout
      if b"backend unavailable" in reason or b"libOpenCL" in reason:
        raise RuntimeError("OpenCL backend unavailable")
      if b"CANNOT LINK EXECUTABLE" in reason:
        raise RuntimeError("Android linker failure")
      raise RuntimeError("ADB "+args[0]+" failed")
    return result.stdout.decode("utf8","replace").strip()

  def status(self):
    raw = self.call("shell", "getprop ro.product.cpu.abi; getprop ro.build.version.sdk; "
                    "if [ -f /EON ]; then echo yes; else echo no; fi; "
                    "if [ -r /data/params/d/IsOnroad ]; then cat /data/params/d/IsOnroad; else echo unknown; fi; "
                    "echo; cat /proc/meminfo | head -4; dumpsys battery | grep temperature")
    fields = [s.strip() for s in raw.splitlines() if s.strip()]
    temp = re.search(r"temperature:\s*(-?\d+)",raw)
    free = re.search(r"MemFree:\s*(\d+)",raw)
    if len(fields)<4:
      raise ValueError("Missing Android status")
    return dict(abi=fields[0],api=fields[1],eon=fields[2],onroad=fields[3] if fields[3] in ("0","1") else "unknown",
                battery_tenths_c=int(temp[1]) if temp else None, free_kb=int(free[1]) if free else None)

  def upload(self, root, files):
    if self.call("shell", "mkdir "+self.folder+" && echo READY")!="READY":
      raise RuntimeError("Cannot create temporary folder")
    self.created = True
    for f in files:
      self.call("push",str(root/f),self.folder+"/"+f)

  def execute(self, name, reference):
    command = CASES[name]
    text = self.call("shell", "cd "+self.folder+" && chmod 700 "+command.split()[0]+
                     " && rm -f result.bin && LD_LIBRARY_PATH=$PWD timeout -k 5 100 ./"+command+
                     " && echo FINISHED")
    if not text.endswith("FINISHED") or re.search(r"error:|enqueue .*error|failed to",text,re.I):
      raise RuntimeError("실행 실패 또는 장치 미지원")
    stats = {k:float(v) for k,v in re.findall(r"(backend|ops|frames|peak_kb|rss_kb|mean_ms|median_ms|p95_ms|first_ms)=([0-9.]+)",text)}
    if stats.get("frames")!=32 or not stats.get("median_ms") or not stats.get("p95_ms"):
      raise ValueError("Missing metrics")
    if name=="split_gpu" and (stats.get("backend")!=3 or not stats.get("ops")):
      raise ValueError("OpenCL not confirmed")
    with tempfile.TemporaryDirectory() as tmp:
      out = Path(tmp)/"result.bin"
      self.call("pull",self.folder+"/result.bin",str(out))
      stats["relative_l2"] = compare(reference,out)
    stats["status"] = "review" if stats["relative_l2"]>.01 else "measured"
    return stats

  def cleanup(self,files):
    if not re.fullmatch(r"/data/local/tmp/c2bench_[a-f0-9]{16}",self.folder):
      raise ValueError("folder")
    if self.call("shell","cd "+self.folder+" && rm -f "+" ".join(files+["result.bin"])+
                 " && cd .. && rmdir "+self.folder+" && echo CLEAN")!="CLEAN":
      raise RuntimeError("임시 폴더 정리 확인 필요")


def main():
  report = {"tests":{}}
  dest = ROOT/("report-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(2)+".json")
  try:
    adb = shutil.which("adb") or str(Path(os.environ.get("LOCALAPPDATA",""))/"Android/Sdk/platform-tools/adb.exe")
    if not Path(adb).is_file():
      raise ValueError("안드로이드 플랫폼 도구가 필요합니다.")
    lines = subprocess.check_output([adb,"devices"],timeout=20).decode().splitlines()[1:]
    active = [s.split() for s in lines if s.strip()]
    if len(active)!=1 or active[0][1:]!=["device"]:
      raise ValueError("연결 승인된 콤마 2 한 대만 연결해 주세요.")
    device = Device(adb,active[0][0])
    files = verify_files(ROOT)
    report["before"] = device.status()
    guard(report["before"])
    report["temp"] = device.folder
    try:
      device.upload(ROOT,files)
      for name in CASES:
        guard(device.status())
        try:
          row=device.execute(name,ROOT/"latest.ref")
        except (ValueError,RuntimeError) as exc:
          row={"status":"failed","reason":str(exc)}
        row["after"]=device.status()
        report["tests"][name]=row
        print(name, row["status"], row.get("median_ms","-"), "ms")
        guard(row["after"])
    finally:
      if device.created:
        device.cleanup(files)
        report["cleaned"]=True
    return 0 if all(t["status"]=="measured" for t in report["tests"].values()) else 2
  except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
    report["stop"] = str(exc) if isinstance(exc,(ValueError,RuntimeError)) else type(exc).__name__
    print(report["stop"])
    return 1
  finally:
    dest.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
    print(dest.name)


if __name__=="__main__":
  sys.exit(main())
