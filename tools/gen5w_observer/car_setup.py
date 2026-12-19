"""Parked-only local diagnostic installer. Never writes vehicle parameters."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid

import direct_setup as setup
from field_run import BASE, ENV, PY, remote
from observe import local_ip

APP="io.c2nav.observer"
ROOT=setup.ROOT
GUARD='set -e; test "$(cat /data/params/d/IsOnroad)" = 0; test "$(cat /data/params/d/IsOffroad)" = 1; '
PREP=GUARD+ENV+PY


def digest(data):
  return hashlib.sha256(data).hexdigest()


def install(call, adb, host, nav, dest):
  if local_ip(host)==local_ip(nav) or any(ipaddress.ip_address(x).is_loopback for x in (host,nav)):
    raise ValueError("same device")
  token=uuid.uuid4().hex
  dest.mkdir(mode=0o700,parents=True,exist_ok=False)
  def log(text):
    print(text,flush=True)
    with (dest/"steps.txt").open("a",encoding="utf8") as f:
      print(text,file=f)
  log("진단 묶음 확인 중")
  setup.kit(BASE)
  apk=BASE/"Observer.apk"
  checksum=json.loads((BASE/"checksums.json").read_text())
  for name in ("Observer.apk","device_snapshot.py"):
    if digest((BASE/name).read_bytes())!=checksum[name]:
      raise ValueError("bundle mismatch")
  def backup(mode):
    result=call(PREP+'"$p" - '+token+" "+mode,data=(BASE/"device_snapshot.py").read_bytes(),timeout=240)
    if not re.fullmatch(rb"verified [1-9][0-9]*",result.strip()):
      raise RuntimeError("backup verification failed")
    return int(result.split()[1])
  def check_receiver():
    state=call(GUARD+"if test -e "+ROOT+"; then cd "+ROOT+
               "; test -f pair.key; test -f trip_priority.py; grep -q ack_pulses direct.py; "+
               "if test -e receiver.lock && kill -0 \"$(cat receiver.lock)\" 2>/dev/null; then exit 19; fi; fi; echo parked")
    if state.strip()!=b"parked":
      raise RuntimeError("not parked or older receiver")
  check_receiver()
  log("정차 상태 확인 · 내비 앱과 기존 설치본 확인 중")
  adb("connect")
  if adb("get-state").strip()!=b"device":
    raise RuntimeError("unauthorized")
  def app_path():
    raw=adb("shell","pm path "+APP).decode().strip()
    if not raw:
      return None
    if not re.fullmatch(r"package:/(?:data|system|mnt)/[\w.+=~/-]+\.apk",raw):
      raise RuntimeError("unexpected application path")
    return raw[8:]
  old=app_path()
  if not old and not re.search(rb"(?i)package:[^\r\n]*(nemesis|hkmc|hyundai|motrex)",adb("shell","pm list packages")):
    raise RuntimeError("head unit not identified")
  old_hash=None
  if old:
    previous=dest/"previous.apk"
    adb("pull",old,str(previous))
    if not previous.read_bytes().startswith(b"PK"):
      raise ValueError("previous APK unavailable")
    old_hash=digest(previous.read_bytes())
    (dest/"previous.sha256").write_text(old_hash,encoding="ascii")
  log("기기 확인 완료 · 콤마 설정과 추가 파일 백업 및 복원 대조 중")
  log("콤마 백업 경로 /data/c2-backup-"+token)
  count=backup("backup")
  log("복원 대조 통과 · 파일 "+str(count)+"개")
  check_receiver()
  if old_hash!=checksum["Observer.apk"]:
    log("내비 진단 앱 설치 중")
    if b"Success" not in adb("install","-r",str(apk)):
      raise RuntimeError("APK install failed")
  installed=app_path()
  if not installed:
    raise RuntimeError("package missing")
  verify=dest/"installed.apk"
  adb("pull",installed,str(verify))
  if digest(verify.read_bytes())!=checksum["Observer.apk"]:
    raise RuntimeError("APK mismatch")
  log("앱 대조 완료 · 수신기 설치와 등록 중")
  check_receiver()
  def guarded(command,**kwargs):
    return call(GUARD+command,**kwargs)
  setup.pair(guarded,host,nav)
  log("인증 응답 확인 · 새 기록 검사 중")
  if call(GUARD+"cd "+ROOT+"; n=0; while test $n -lt 12; do "+
          "for f in records/trip-*.jsonl; do if test -f \"$f\" && test \"$f\" -nt paired.ok && grep -q elapsed_ms \"$f\" && grep -q gps \"$f\"; then echo received; exit 0; fi; done; n=$((n+1)); sleep 1; done; exit 21").strip()!=b"received":
    raise RuntimeError("no fresh record")
  if backup("verify")!=count:
    raise RuntimeError("backup mismatch")
  log("기록 생성과 원본 설정 대조 완료 · 위성 수신 및 주행 성능은 별도 확인")


if __name__=="__main__":
  host=local_ip(input("정차 상태에서 콤마 무선 주소 입력 > ").strip())
  nav=local_ip(input("네메시스 무선 주소 입력 > ").strip())
  keys=[p for p in (Path.home()/".ssh").glob("c2_legion7_*") if p.is_file() and not p.suffix]
  if len(keys)!=1:
    raise SystemExit("기존 콤마 접속 키 확인 필요")
  exe=shutil.which("adb") or str(Path(os.environ["LOCALAPPDATA"])/"Android/Sdk/platform-tools/adb.exe")
  def adb(*args):
    serial=nav+":5555"
    cmd=[exe,"connect",serial] if args==("connect",) else [exe,"-s",serial,*args]
    return subprocess.run(cmd,stdout=subprocess.PIPE,check=True,timeout=90).stdout
  def call(command,**kwargs):
    return remote(host,keys[0],8022,command,**kwargs)
  folder=BASE/"runs"/uuid.uuid4().hex
  try:
    install(call,adb,host,nav,folder)
  except Exception as exc:
    print("중단 ·",type(exc).__name__,"· 마지막 단계와 백업 경로 확인",folder)
    if isinstance(exc,subprocess.CalledProcessError):
      print("종료 번호",exc.returncode)
    raise SystemExit(1)
