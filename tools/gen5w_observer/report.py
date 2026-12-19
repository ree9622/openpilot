"""Summarize an observer capture without exposing raw locations or device identifiers."""
import json
import sys
from collections import Counter


def summarize(stream):
  params = json.loads(next(stream))["settings"]
  flags = []
  for key, value, reason in (
      ("StockNaviSpeedEnabled", 0, "순정 단속 속도 사용 꺼짐"),
      ("SpeedLimitDecelOff", 1, "제한속도 감속 중지"),
      ("OpkrVariableCruise", 0, "가변 크루즈 꺼짐"),
      ("CruiseStatemodeSelInit", 0, "시작 모드에서 내비 목표 속도 미사용")):
    if key not in params:
      flags.append(key + " 미확인")
    elif params[key] == value:
      flags.append(reason)
  if params.get("OPKRNaviSelect") in (4, 5):
    flags.append("외부 내비 선택으로 순정 단속 속도 분기 제외")
  if "OPKRNaviSelect" not in params:
    flags.append("내비 선택 미확인")
  counts, fields = Counter(), Counter()
  missing = 0
  last = 0
  for line in stream:
    item = json.loads(line)
    kind = item["kind"]
    counts[kind] += 1
    missing += max(0, item["seq"] - last - 1) if last else 0
    last = item["seq"]
    for name in item["fields"]:
      fields[kind+"."+name] += 1
  return {"설정 점검": flags, "종류별 수신": dict(counts), "숫자 항목별 수신": dict(fields),
          "중간 순번 누락": missing,
          "주의": "초기 설정과 수신 건수만 확인합니다. 주행 중 모드, 단속 위치와 속도의 정확성은 판정하지 않습니다."}


if __name__ == "__main__":
  with open(sys.argv[1], encoding="ascii") as source:
    print(json.dumps(summarize(source), ensure_ascii=False, indent=2))
