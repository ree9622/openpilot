"""One-time pairing, report retrieval and validated offline index sync from the laptop."""
import argparse
import hashlib
import io
import ipaddress
import json
from pathlib import Path
import re
import secrets
import uuid
import zipfile

from auto_update import current, refresh
from field_run import BASE, ENV, PY, FILES, launch_nav, remote
from observe import local_ip

ROOT="/data/c2-observer"
CHECK = """import hashlib,sys; sys.exit(hashlib.sha256(open("%s","rb").read()).hexdigest() != "%s")"""


def kit(base):
  meta, db = current(base)
  hashes = json.loads((base/"checksums.json").read_text(encoding="ascii"))
  buf=io.BytesIO()
  with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as archive:
    for name in FILES+("direct.py","drive_report.py"):
      data=(db if name=="field.db" else base/name).read_bytes()
      if hashlib.sha256(data).hexdigest()!=(meta["sha"] if name=="field.db" else hashes[name]):
        raise ValueError("invalid bundle")
      archive.writestr(name,data)
  return buf.getvalue()


def pair(call, address, nav):
  if local_ip(nav)==address or ipaddress.ip_address(nav).is_loopback:
    raise ValueError("invalid navigation address")
  data=kit(BASE)
  tag=uuid.uuid4().hex
  prep="set -e; umask 077; "+ENV+PY
  if call("if test -d "+ROOT+"; then echo exists; fi").strip()!=b"exists":
    stage=ROOT+"-"+tag
    cmd=(prep+"mkdir "+stage+"; cd "+stage+"; cat > kit.zip; "+
         '"$p" -c \''+(CHECK%("kit.zip",hashlib.sha256(data).hexdigest()))+"'; "+
         '"$p" -m zipfile -e kit.zip .; "$p" -c \'import secrets; from field_gps import FieldIndex; '
         'from cereal import messaging; from common.clock import sec_since_boot; FieldIndex("field.db"); '
         'open("pair.key","x").write(secrets.token_hex(32))\'; '
         'test ! -e '+ROOT+'; mv '+stage+' '+ROOT)
    call(cmd,data=data,timeout=90)
  cd=prep+"cd "+ROOT+"; "
  # Reuse the device-local random key after a failed registration, never print it.
  # An old standalone receiver cannot produce health samples. Preserve its records.
  key=call(cd+"test -f direct.py; cat pair.key").strip()
  if call(cd+"if test -f trip_events.py; then echo events; fi").strip()!=b"events":
    print("기존 수신기 보존 · 보조 해제와 설정 속도 표본은 진단 수신기 2.1부터 지원합니다.")
  if call(cd+"if grep -q ack_pulses direct.py; then echo installed; fi").strip()!=b"installed":
    print("기존 등록 폴더를 보존합니다. 자동 재접속에는 개발판 1.7 수신기가 필요합니다.")
    cd += 'test -f /data/openpilot/tools/gen5w_observer/direct.py; grep -q ack_pulses /data/openpilot/tools/gen5w_observer/direct.py; '
    cd += 'test -e receiver.lock && kill -0 "$(cat receiver.lock)" 2>/dev/null || exit 17; '

  if not re.fullmatch(b"[0-9a-f]{64}",key):
    raise ValueError("invalid device state")
  call(cd+'touch enabled; if ! test -e receiver.lock || ! kill -0 "$(cat receiver.lock)" 2>/dev/null; then '
       'nohup "$p" direct.py > direct.log 2>&1 </dev/null & fi')
  call(cd+'n=0; until test -e receiver.lock && kill -0 "$(cat receiver.lock)" 2>/dev/null; do '
       'n=$((n+1)); test "$n" -lt 12; sleep 1; done')
  before=call(cd+"if test -f paired.ok; then cat paired.ok; fi")
  launch_nav(nav,tag,address.encode()+b"\n"+key+b"\n",900,register=True)
  after=call(cd+"n=0; while test \"$n\" -lt 18; do if test -e paired.ok && test \"$(cat paired.ok)\" != '"+
             (before.strip().decode() if re.fullmatch(b"[0-9a-f]{32}",before.strip()) else "")+
             "'; then echo connected; break; fi; sleep 1; n=$((n+1)); done")
  if after.strip()!=b"connected":
    raise RuntimeError("내비 인증 미확인. 다른 진단이 진행 중인지 확인하세요.")
  boot=call("grep -q c2observer /data/openpilot/selfdrive/manager/process_config.py && echo supported || echo manual")
  print("직접 연결 확인", "개발판 재시작 지원" if boot.strip()==b"supported" else "현재 부팅에서만 작동")


def sync(call, base):
  change=refresh(base)
  meta, path=current(base)
  cd="set -e; umask 077; "+ENV+PY+"cd "+ROOT+"; "
  sha=call(cd+'"$p" -c \'import hashlib; print(hashlib.sha256(open("field.db","rb").read()).hexdigest())\'').strip()
  if sha.decode()==meta["sha"]:
    print("기기 자료 동일",change)
    return
  tmp="stage-"+uuid.uuid4().hex
  call(cd+'cat > '+tmp+'; "$p" -c \''+(CHECK%(tmp,meta["sha"]))+
       '\'; "$p" -c \'import os,sqlite3; p="'+tmp+'"; db=sqlite3.connect(p); '
       'ok=db.execute("pragma integrity_check").fetchone()==("ok",) and db.execute("select count(*) from cameras").fetchone()[0]>=35000; '
       'db.close(); ok or __import__("sys").exit(8); os.link("field.db",p+".old"); os.replace(p+".old","previous.db"); '
       'os.replace(p,"field.db")\'',data=path.read_bytes(),timeout=90)
  verified=call(cd+'"$p" -c \'import hashlib; print(hashlib.sha256(open("field.db","rb").read()).hexdigest())\'').strip()
  if verified.decode()!=meta["sha"]:
    raise ValueError("device readback mismatch")
  print("기기 색인 갱신 완료. 다음 관측부터 적용", change)


def completed_data(read):
  import time
  for pause in (0, .2, .5):
    if pause:
      time.sleep(pause)
    try:
      data = read()
      if len(data)>4100000:
        return None
      if data and data.strip():
        last = json.loads(data.splitlines()[-1])
        if isinstance(last,dict) and isinstance(last.get("summary"),dict):
          return data
    except (PermissionError, json.JSONDecodeError, UnicodeDecodeError):
      continue
  return None


def retrieve(call, dest):
  out=dest/"reports"
  out.mkdir(exist_ok=True)
  names=call("cd "+ROOT+"/records && ls -1t trip-*.jsonl | head -20").decode().splitlines()
  from drive_report import write_report
  for name in names:
    if not re.fullmatch(r"trip-[0-9a-f]{16}\.jsonl",name) or (out/name).exists():
      continue
    data=completed_data(lambda:call("cat "+ROOT+"/records/"+name))
    if not data:
      print("기록 중이거나 읽기 미완료 · 다음에 재확인",name)
      continue
    with (out/name).open("xb") as f:
      f.write(data)
    write_report(out/name)
  print("완료된 진단 보고서",len(list(out.glob("*.report.md"))))


if __name__=="__main__":
  cli=argparse.ArgumentParser()
  cli.add_argument("mode",choices=["pair","sync","report"])
  cli.add_argument("--host")
  cli.add_argument("--port",type=int,choices=[22,8022],default=8022)
  cli.add_argument("--key",type=Path)
  args=cli.parse_args()
  host=local_ip(args.host or input("콤마 무선 주소> ").strip())
  if ipaddress.ip_address(host).is_loopback:
    cli.error("실제 사설 주소가 필요합니다.")
  keys=[args.key] if args.key else [p for p in (Path.home()/".ssh").glob("c2_legion7_*") if p.is_file() and not p.suffix]
  if len(keys)!=1:
    cli.error("--key 옵션으로 기존 키 파일을 지정하세요.")
  def run(cmd,**kwargs):
    return remote(host,keys[0],args.port,cmd,**kwargs)
  if args.mode=="pair":
    pair(run,host,input("네메시스 무선 주소> ").strip())
  elif args.mode=="sync":
    sync(run,BASE)
  else:
    retrieve(run,BASE)
    sync(run,BASE)
