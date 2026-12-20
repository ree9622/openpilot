"""Laptop entry point. Only a verified local C2 is queried. No device files created."""
import ipaddress
import json
import math
from pathlib import Path
import re
import subprocess
import uuid

class CheckError(ValueError):
  pass


BASE=Path(__file__).resolve().parent
COMMAND=("export PATH=/system/comma/usr/bin:$PATH; export PYTHONDONTWRITEBYTECODE=1; "
         "export PYTHONPATH=/data/openpilot:/data/openpilot/pyextra; "
         "p=$(command -v python3 || command -v python) || exit 11; exec \"$p\" -B -")
LABELS={"UseRadarTrack":"개별 레이더 물체 신호 사용 설정",
        "openpilotLongitudinalControl":"콤마 종방향 제어 구성","sccBus":"크루즈 통신망 번호",
        "pcmCruise":"순정 크루즈 상태 연동","radarOffCan":"차량 통신망 레이더 미사용 표시",
        "stoppingControl":"저속 정지 제어 지원 표시","vEgoStopping":"정지 전환 기준 속력 (m/s)",
        "vEgoStarting":"출발 전환 기준 속력 (m/s)","stopAccel":"정지 목표 가속도 (m/s²)",
        "stoppingDecelRate":"정지 감속 변화율 (m/s³)","RadarDisable":"순정 레이더 비활성 설정",
        "StoppingDistAdj":"정지 거리 조정","StoppingDist":"저장 정지 거리 (m)",
        "E2ELong":"모델 기반 종방향 계획","CustomTREnabled":"맞춤 추종 간격",
        "DynamicTRGap":"동적 추종 단계","ShowStopLine":"정지선 설정",
        "CruiseGap1":"1단계 기본 추종 간격 (초)","CruiseGap2":"2단계 기본 추종 간격 (초)",
        "CruiseGap3":"3단계 기본 추종 간격 (초)","CruiseGap4":"4단계 기본 추종 간격 (초)"}


def read_device(address,home):
  ip=ipaddress.IPv4Address(address)
  if not any(ip in ipaddress.IPv4Network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
    raise CheckError("개인 무선망 주소만 사용할 수 있습니다.")
  keys=[p for p in (home/".ssh").glob("c2_legion7_*") if p.is_file() and not p.suffix]
  if len(keys)!=1:
    raise CheckError("등록된 콤마 접속 키 하나가 필요합니다.")
  args=["ssh","-T","-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","ConnectTimeout=6",
        "-o","StrictHostKeyChecking=yes","-o","UpdateHostKeys=no","-o","ClearAllForwardings=yes"]
  hosts=home/"repos/c2-build-lab/c2-knownhosts"
  if hosts.is_file():
    lines=hosts.read_text(encoding="ascii").splitlines()
    if len(lines)!=1 or not re.fullmatch(r"\[[0-9.]+\]:8022 ssh-[a-z0-9-]+ [A-Za-z0-9+/=]+",lines[0]):
      raise CheckError("기존 장비 등록 정보 확인 필요")
    args.extend(["-o","HostKeyAlias="+lines[0].split()[0],"-o","UserKnownHostsFile="+hosts.as_posix()])
  args.extend(["-i",str(keys[0]),"-p","8022","root@"+str(ip),COMMAND])
  result=subprocess.run(args,input=(BASE/"parked_probe.py").read_bytes(),capture_output=True,timeout=25,check=True)
  if len(result.stdout)>8192:
    raise CheckError("응답 형식 미확인")
  return json.loads(result.stdout)


def describe(payload):
  if payload.get("error")=="offroad":
    raise CheckError("주행 종료 상태가 확인되지 않아 중단했습니다. 주차 후 콤마가 주행 화면을 종료해야 합니다.")
  if payload.get("schema")!=1:
    raise CheckError("진단 응답 형식 미확인")
  cp=payload.get("CarParams") or {}
  cached=payload.get("CarParamsCache") or {}
  settings=payload.get("settings") or {}
  def mode(data):
    v=data.get("openpilotLongitudinalControl")
    return "콤마 종방향 제어 설정" if v is True else "콤마 종방향 제어 꺼짐 · 순정 작동 여부 미확인" if v is False else "미확인"
  lines=["콤마 2 정차 진단","차량 설정 원본 · "+mode(cp),"이전 저장본 · "+mode(cached),
         "설정은 당시 실제 제동 담당이나 브레이크 작동을 입증하지 않습니다."]
  if cp and cached and any(cp[k]!=cached[k] for k in cp.keys() & cached.keys()):
    lines.append("주의 · 차량 설정 원본과 저장본이 다릅니다. 같은 시점의 자료로 해석하지 마세요.")
  if type(cp.get("sccBus")) is int and type(settings.get("RadarDisable")) is bool and type(cp.get("openpilotLongitudinalControl")) is bool:
    if (settings["RadarDisable"] or cp["sccBus"]==2)!=cp["openpilotLongitudinalControl"]:
      lines.append("주의 · 개인판의 구성 조건과 읽은 결과 불일치. 설치 버전 또는 설정 시점 확인 필요.")
  rev=payload.get("revision")
  lines.append("설치본 식별값 · "+(rev[:12] if isinstance(rev,str) and re.fullmatch("[a-f0-9]{40}",rev) else "미확인"))
  for heading,data in (("저장 설정",settings),("차량 설정 원본",cp),("이전 저장본",cached)):
    lines.extend(["",heading])
    if not data or data.get("unreadable") or data.get("unsupported"):
      lines.append("없음 또는 해석 불가")
      continue
    for key,label in LABELS.items():
      if key not in data:
        continue
      v=data[key]
      text="미확인"
      if type(v) is bool:
        text="예" if v else "아니요"
      elif type(v) in (int,float) and math.isfinite(v):
        text=str(round(v/10,1) if key=="StoppingDist" or key.startswith("CruiseGap") else v)
      lines.append(label+" · "+text)
  route={True:"개별 레이더 물체",False:"순정 크루즈의 앞차 정보"}.get(settings.get("UseRadarTrack"),"미확인")
  lines.append("개인판 기준 입력 설정 · "+route+" · 실제 수신 여부는 미확인")
  if cp.get("radarOffCan") is True:
    lines.append("주의 · 차량 설정에서 레이더 입력 미사용 표시가 확인됐습니다.")
  if settings.get("CustomTREnabled") is True:
    lines.append("맞춤 추종 사용 중 · 동적 단계의 실제 적용 간격은 속도에 따라 달라질 수 있습니다.")
  if not cp or cp.get("unreadable") or cp.get("unsupported"):
    lines.append("원본 미확인 · 저장본과 개별 설정만으로 제어 주체를 추정하지 않았습니다.")
  return "\n".join(lines)


def main():
  try:
    address=input("주차 후 콤마 네트워크 화면의 주소만 입력해 주세요 > ").strip()
    text=describe(read_device(address,Path.home()))
    path=BASE/("PARKED-"+uuid.uuid4().hex[:10]+".txt")
    with path.open("x",encoding="utf-8-sig") as f:
      f.write(text+"\n")
    print(text,"\n저장 파일",path.name)
  except CheckError as error:
    raise SystemExit(str(error))
  except (subprocess.SubprocessError,OSError):
    raise SystemExit("접속 또는 저장 실패 · 전원, 같은 무선망, 기존 장비 등록과 키를 확인해 주세요.")
  except (ValueError,AttributeError,TypeError):
    raise SystemExit("진단 중단 · 주소, 주행 종료 상태, 장비 등록 정보 또는 응답 형식을 확인해 주세요.")


if __name__=="__main__":
  main()
