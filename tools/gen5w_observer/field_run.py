"""Windows launcher for an already trusted Comma Two. No service installation."""
import argparse
import hashlib
import io
import os
import shutil
import tempfile
import secrets
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid
import zipfile

from observe import local_ip, pairing

FILES = ("field_gps.py", "observe.py", "turn_feed.py", "bridge_receiver.py", "stop_review.py", "wheel_review.py", "public_steering.py", "command_compare.py", "trip_events.py", "trip_priority.py", "delay_review.py", "trip_review.py", "trip_health.py", "trip_view.html", "field.db")
BASE = Path(__file__).resolve().parent
ENV = ("export PATH=/system/comma/usr/bin:$PATH; "
       "export PYTHONPATH=/data/openpilot:/data/openpilot/pyextra; "
       "export PYTHONDONTWRITEBYTECODE=1; ")
PY = 'p=$(command -v python3 || command -v python) || exit 11; '


def pack(folder, address, once=None):
  buffer = io.BytesIO()
  hashes = json.loads((folder/"checksums.json").read_text(encoding="ascii"))
  with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
    for name in FILES:
      if name=="field.db" and (folder/"catalog.json").exists():
        from auto_update import current
        meta, source = current(folder)
        hashes[name]=meta["sha"]
        data=source.read_bytes()
      else:
        data = (folder/name).read_bytes()
      if hashes[name] != hashlib.sha256(data).hexdigest():
        raise ValueError("package checksum error: "+name)
      archive.writestr(name, data)
    pair = folder/"nav-pair.txt"
    if once:
      archive.writestr(pair.name, once)
    elif pair.is_file():
      if pairing(pair)[0] != address:
        raise ValueError("pair address mismatch")
      archive.write(pair, pair.name)
  return buffer.getvalue()


def remote(address, key, port, command, data=None, timeout=35):
  return subprocess.run(["ssh", "-T", "-o", "StrictHostKeyChecking=yes",
                         "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                         "-o", "ConnectTimeout=6", "-i", str(key), "-p", str(port),
                         "root@"+address, command], input=data, stdout=subprocess.PIPE,
                        check=True, timeout=timeout).stdout


def launch_nav(host, tag, once, seconds, register=False):
  host = local_ip(host)
  if ipaddress.ip_address(host).is_loopback or not re.fullmatch("[0-9a-f]{32}", tag):
    raise ValueError("invalid target")
  adb = shutil.which("adb") or str(Path(os.environ["LOCALAPPDATA"])/"Android/Sdk/platform-tools/adb.exe")
  subprocess.run([adb, "connect", host+":5555"], stdout=subprocess.PIPE, check=True, timeout=12)
  def shell(command, data=None):
    return subprocess.run([adb, "-s", host+":5555", "shell", "-T", command],
                          input=data, stdout=subprocess.PIPE, check=True, timeout=15).stdout
  if not re.search(rb"versionCode=6\b" if register else rb"versionCode=[456]\b", shell("dumpsys package io.c2nav.observer")):
    raise ValueError("missing compatible bridge")
  folder = "/sdcard/Android/data/io.c2nav.observer/files"
  target = folder+"/once-"+tag+".txt"
  shell("mkdir -p "+folder+" && test ! -e "+target)
  with tempfile.TemporaryDirectory() as work:
    file = Path(work)/"once.txt"
    file.write_bytes(once)
    subprocess.run([adb, "-s", host+":5555", "push", str(file), target],
                   check=True, stdout=subprocess.PIPE, timeout=15)
  answer = shell("am start -W -n 'io.c2nav.observer/.Main$Paired' --es c2session "+tag+" --ei seconds "+str(int(seconds))+(" --ez register true" if register else ""))
  if b"Status: ok" not in answer:
    raise ValueError("launch not confirmed")


def runner(address, key, port, seconds, dest, resume=None, nav=None):
  address = local_ip(address)
  if ipaddress.ip_address(address).is_loopback or not 1 <= seconds <= 1800:
    raise ValueError("invalid host or duration")
  tag = resume or uuid.uuid4().hex
  if not re.fullmatch("[0-9a-f]{32}", tag):
    raise ValueError("invalid run id")
  path = "/data/local/tmp/c2check-"+tag
  def call(command, **kwargs):
    return remote(address, key, port, command, **kwargs)
  if not resume:
    if nav and (local_ip(nav) == address or ipaddress.ip_address(nav).is_loopback):
      raise ValueError("different devices required")
    once = (address+"\n"+secrets.token_hex(32)+"\n").encode() if nav else None
    data = pack(BASE, address, once)
    digest = hashlib.sha256(data).hexdigest()
    print("진단 번호", tag, flush=True)
    print("회전 수신 대기" if nav or (BASE/"nav-pair.txt").is_file() else "위성 위치 전용", flush=True)
    cmd = ("set -e; umask 077; "+ENV+PY+
           'test -d /data/openpilot/cereal; "$p" -c \'import sys,sqlite3; '
           'sys.exit(0 if sys.version_info >= (3,6) else 1)\'; '
           "mkdir "+path+"; cd "+path+"; cat > kit.zip; "
           '"$p" -c \'import hashlib,sys; sys.exit(hashlib.sha256(open("kit.zip","rb").read()).hexdigest() != "'+
           digest+'")\'; "$p" -m zipfile -e kit.zip .; '
           '"$p" -c \'from cereal import messaging; from common.clock import sec_since_boot; '
           'from field_gps import FieldIndex; FieldIndex("field.db")\'; '
           'command -v nohup >/dev/null; '
           'nohup "$p" field_gps.py --seconds '+str(seconds)+' --out result.jsonl '+
           ("--pair nav-pair.txt " if nav or (BASE/"nav-pair.txt").is_file() else "")+
           '> run.log 2>&1 </dev/null & echo $! > pid')
    call(cmd, data=data, timeout=90)
  print("기록 확인 중입니다. 연결이 끊겨도 진단 번호로 다시 가져올 수 있습니다.", flush=True)
  wait = ('cd '+path+' || exit 12; n=0; while kill -0 "$(cat pid)" 2>/dev/null && '
          '[ "$n" -lt '+str(seconds+20)+' ]; do '
          'if grep -q "^ready" run.log; then echo ready; break; fi; sleep 1; n=$((n+1)); done; '
          'grep -q "^ready" run.log || exit 13')
  call(wait, timeout=35)
  if nav and not resume:
    try:
      launch_nav(nav, tag, once, seconds)
      print("네메시스 실행 요청 완료. 실제 연결은 결과의 connected 항목으로 확인합니다.")
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
      print("네메시스 연결 미확인. 콤마 단독 기록을 계속합니다.")
  print("기록기 시작 확인. 위성 수신 상태는 종료 후 집계합니다.", flush=True)
  raw = call('cd '+path+' || exit 12; n=0; while kill -0 "$(cat pid)" 2>/dev/null && '
             '[ "$n" -lt '+str(seconds+20)+' ]; do sleep 2; n=$((n+2)); done; '
             'cat result.jsonl', timeout=seconds+45)
  if not raw or len(raw) > 16000000:
    raise ValueError("empty or oversized result")
  result = json.loads(raw.splitlines()[-1])
  if not isinstance(result.get("summary"), dict):
    raise ValueError("incomplete result")
  out = dest/("result-"+tag+".jsonl")
  with out.open("xb") as f:
    f.write(raw)
  from drive_report import write_report
  write_report(out)
  print(out, result["summary"])
  if nav:
    print("네메시스 연결 확인" if result["summary"].get("connected") else "네메시스 연결 미확인")
    print("실제 회전·재탐색 수신", result["summary"].get("turns", 0))
  return result["summary"]


if __name__ == "__main__":
  p = argparse.ArgumentParser()
  p.add_argument("--host")
  p.add_argument("--port", type=int, choices=(22, 8022), default=8022)
  p.add_argument("--key", type=Path, default=None)
  p.add_argument("--seconds", type=int, default=900)
  p.add_argument("--resume")
  p.add_argument("--both", action="store_true")
  args = p.parse_args()
  try:
    if args.key is None:
      keys = [k for k in (Path.home()/".ssh").glob("c2_legion7_*") if k.is_file() and not k.suffix]
      if len(keys) != 1:
        print("기존 콤마 접속 키 하나를 --key 옵션으로 지정해 주세요.")
        sys.exit(1)
      args.key = keys[0]
    counts = runner(args.host or input("콤마 2의 현재 무선 주소를 입력하세요> ").strip(),
                    args.key, args.port, args.seconds, BASE, args.resume,
                    input("네메시스 무선 주소를 입력하세요> ").strip() if args.both else None)
    if not any(counts.get(k) for k in ("no_candidate", "ambiguous", "unknown_road_or_direction",
                                       "unknown_level", "consistent")):
      print("이동 중 대조 가능한 위치가 없습니다. 정차 또는 수신 상태를 확인하세요.")
      sys.exit(2)
  except (ValueError, OSError, subprocess.SubprocessError, KeyError) as exc:
    print("진단 미완료", type(exc).__name__, getattr(exc, "returncode", ""))
    if isinstance(exc, ValueError):
      print("주소, 연결 파일, 패키지 무결성 또는 결과 파일의 종료 기록을 확인하세요.")
    sys.exit(1)
