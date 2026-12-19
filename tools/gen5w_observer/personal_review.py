"""Validate that the decision ledger covers every personal-only commit."""
from pathlib import Path
import csv
import re
import subprocess
from collections import Counter

OLD="490b50f5243de60dad0399b59643b0b2cd75eb87"
DEV="8a150f4611ed99c76cad2e1ab12954e6fa53417a"
BASE=Path(__file__).resolve().parent
OVERRIDES={
 "2650efc":("현행 유지","차량 제어기에서 has_plan_sample로 유효성과 배열 길이를 검사한다. 옛 대체값은 이식하지 않는다."),
 "11aee4e":("현행 유지","빌드에서 메모리 부족 시 동시 작업 수를 줄여 재시도한다. 화면 재시작 코드는 제외한다."),
 "788e3ab":("현행 유지","상태 발행의 통신 지연 개선만 유지한다. 제어 주기마다 기록하는 동작은 제외한다."),
 "12a4aed":("현행 유지","제어와 장기 계획의 기존 설정 읽기 객체 재사용을 유지한다. 추가 변경은 처리량을 측정한 뒤 검토한다."),
 "3f9993d":("부분 채택","설정 접근 비용 절감만 선별한다. 모듈 초기화까지 일괄 변경하지 않는다."),
 "fbb9bb7":("이식 제외","가상 시험에서 추종 오차는 줄었으나 잡음 조건의 출력 총변동이 크게 늘었다. 비교용 원본만 보관한다."),
 "c44666c":("이식 제외","기존 학습 및 변화율 보상 관련 수정이다. 두 기능을 제외하므로 종속 코드도 제외한다."),
 "5646dcf":("부분 채택","기존 오류 보고와 겹치지 않는 장비 내 진단만 남긴다. 자동 외부 전송은 추가하지 않는다."),
 "36de7f2":("검증 보류","잠금과 보존 시험을 우선한다. 기록 삭제 기능은 이식하지 않는다."),
}


def make(dest):
  ids=subprocess.check_output(["git","-C",str(BASE),"rev-list",OLD,"--not",DEV],text=True).splitlines()
  keys={s[:7]:s for s in ids}
  rows=[]
  groups={"선별":"부분 채택","보류":"검증 보류","제외":"이식 제외","기록":"문서 보존","병합":"병합 이력","일부 반영":"현행 유지"}
  for key,old,text in re.findall(r"^\| ([a-f0-9]{7}) \| ([^|]+) \| (.*) \|$", (BASE/"CUSTOM.md").read_text(encoding="utf-8-sig"),re.M):
    kind,note=OVERRIDES.get(key,(groups[old],text))
    rows.append((keys[key],kind,note))
  if len(rows)!=len(ids) or {r[0] for r in rows}!=set(ids):
    raise ValueError("incomplete coverage")
  with dest.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["개인판 변경 번호","권고","판단 근거와 범위"])
    w.writerows(rows)
  return Counter(r[1] for r in rows)


if __name__=="__main__":
  import sys
  print(make(Path(sys.argv[1])))
