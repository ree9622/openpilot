"""Offline comparison of five-second diagnostic windows. No coordinates or route names."""
import argparse
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path


def evaluate(rows, labels=None):
  labels = {} if labels is None else labels
  if not isinstance(labels,dict) or any(not k.isdigit() or str(int(k))!=k or int(k)%5 or
        type(v) is not bool for k,v in labels.items()):
    raise ValueError("expected five-second window start -> boolean")
  spans = defaultdict(Counter)
  last = -1
  closed = False
  for row in rows:
    if closed:
      raise ValueError("trailing data")
    if "summary" in row:
      closed = True
      continue
    stamp = row["elapsed_ms"]
    if type(stamp) is not int or not last <= stamp <= 1800000 or stamp<0:
      raise ValueError("invalid timestamp")
    last = stamp
    w = spans[stamp//5000*5]
    g = row.get("gps")
    if g:
      status = g.get("status")
      if status == "no_candidate":
        w["negative"] += 1
      elif (status in ("unknown_road_or_direction","unknown_level","consistent") and
            g.get("alignment")=="along" and len(g.get("nearby_layers",[]))==1 and
            ("speed" in g.get("candidate_types",[]) or g.get("section") in ("start","end"))):
        w["positive"] += 1
      else:
        w["held"] += 1
    turn = row.get("turn",{})
    if turn.get("maneuver")=="factory" and 0 < turn.get("nextcamspdlimit",0) <= 130 and 0 < turn.get("nextcamdist",0) <= 600:
      w["factory_hint"] += 1
  if any(int(k) not in spans for k in labels):
    raise ValueError("label outside recording")
  counts = Counter()
  events = []
  for start,w in sorted(spans.items()):
    if w["positive"]>=2 and not w["negative"]:
      pred = True
    elif w["negative"]>=3 and not w["positive"] and not w["held"]:
      pred = False
    else:
      pred = None
    truth = labels.get(str(start))
    if pred is None:
      status = "held"
    elif truth is None:
      status = "unverified"
    else:
      status = ("tp" if truth else "fp") if pred else ("fn" if truth else "tn")
    counts[status] += 1
    if truth is not None:
      counts["labelled"] += 1
    if w["factory_hint"] and pred is False:
      counts["review_factory"] += 1
    events.append(dict(start_s=start, candidate=pred, truth=truth, status=status,
                       factory_hint=bool(w["factory_hint"])))
  n = sum(counts[k] for k in ("tp","tn","fp","fn"))
  return dict(complete=closed, windows=len(spans), judged=n, counts=dict(counts),
              false_positives=counts["fp"] if counts["fp"]+counts["tn"] else None,
              false_negatives=counts["fn"] if counts["fn"]+counts["tp"] else None,
              events=events)


def write_report(path, labels=None, demo=False):
  path = Path(path)
  with path.open(encoding="ascii") as f:
    rows = [json.loads(line) for line in f]
    report = evaluate(rows, labels)
  from trip_health import summary, render
  report["health"] = summary(rows)
  from trip_review import review
  report["review"] = review(rows)
  from delay_review import analyze
  report["delay"] = analyze(rows)
  from trip_priority import classify
  report["priority"] = classify(rows,report)
  from trip_events import transitions
  report["transitions"] = transitions(rows)
  from stop_review import analyze as stop_review
  from wheel_review import analyze as wheel_review
  report["low_speed"]=stop_review(rows)
  report["wheel"]=wheel_review(rows)
  report["demo"] = demo
  counts = report["counts"]
  def value(n):
    return "미검증" if n is None else str(n)
  lines = ["# 단속카메라 대조 결과", "",
           "기록 종료 확인" if report["complete"] else "기록 중단 · 불완전 자료",
           "","5초 구간 {}개 중 정답 대조 {}개, 판단 보류 {}개".format(
             report["windows"],report["judged"],counts.get("held",0)),
           "오탐 {} · 미탐 {}".format(value(report["false_positives"]),value(report["false_negatives"])),
           "순정 안내와 추가 대조가 필요한 구간 {}개".format(counts.get("review_factory",0)),
           "", "단위는 장비 수가 아닌 5초 구간입니다. 순정 안내 원시값은 정답으로 사용하지 않습니다.",
           "", "|시작 초|속도 단속 후보|판정|순정 단서|","|---:|---|---|---|"]
  status = dict(held="보류",unverified="미검증",tp="일치",tn="없음 일치",fp="오탐",fn="미탐")
  for row in report["events"]:
    lines.append("|{}|{}|{}|{}|".format(row["start_s"],{None:"보류", True:"있음",False:"없음"}[row["candidate"]],
                 status[row["status"]],"있음" if row["factory_hint"] else "-"))
  health = report["health"]
  lines.extend(["", "## 조향과 장비 상태", "",
                "추종 지연 추정 "+("자료 부족 또는 불일치" if report["delay"]["ms"] is None else str(report["delay"]["ms"])+"밀리초"),
                "작동 조향 방식 "+(" · ".join(health["methods"]) or "미수신"),
                "장비 표본 {}개".format(health["samples"]),
                "카메라 보정 "+{0:"진행 중",1:"완료",2:"유효하지 않음"}.get(health["calibration"],"미수신")])
  for k, title in [("wheel_deg","조향각(도)"),("mean_offset_deg","평균 보정각(도)"),
                   ("applied_ratio","적용 조향비"),("cpu_c","중앙 처리 장치(도)"),
                   ("gpu_c","그래픽 처리 장치(도)"),("free_gib","남은 공간(기비바이트)"),
                   ("inference_ms","모델 계산(밀리초)"),("drop_percent","누락률(퍼센트)")]:
    m = health["metrics"][k]
    lines.append("- "+title+" "+("최소 {low} · 평균 {mean} · 최대 {high}".format(**m) if m else "미수신"))
  lines.append("연결 공백 {gaps}회 · 재수신 {resumed}회 · 종료 사유 {reason}".format(**report["review"]["link"]))
  wheel = report["review"]["steering"]
  nav = report["review"]["navigation"]
  lines.extend(["","## 직선 구간 조향과 회전 안내","",
                "10초 구간 검사 {checked}개 · 제외 {skipped}개".format(**wheel),
                "차선 중심은 카메라 기준 추정치입니다. 회전 안내는 단속 정답이 아닙니다."])
  for item in wheel["alerts"]+nav["events"]:
    lines.append("- {start_s}초 · {title}".format(**item))
  priority=report["priority"]
  head=["# 주행 종합 검토", "",
        "조향 검사 {}구간 · 가속도 표본 {}개 · 검토 후보 {}건".format(
          priority["steering_windows"],priority["acceleration_samples"],len(priority["items"])),
        "검토 순서는 위험 등급이 아닙니다. 같은 시간에 관측한 정보로 감속 원인을 단정하지 않습니다."]
  head.extend("- "+reason for reason in priority["gaps"])
  head.extend("- {priority}순위 · {start_s}초 · {title} · {detail}".format(**e) for e in priority["items"])
  changes = report["transitions"]
  head.extend(["","## 해제와 설정 속도", "비교 가능 표본 쌍 · 보조 {assist_pairs} · 설정 속도 {speed_pairs} · 읽기 오류 표본 {failures}".format(**changes),
               "같은 시점의 신호만 표시하며 원인은 미확인입니다."])
  head.extend("- {t}초 · {title} · {detail}".format(**e) for e in changes["items"])
  slow=report["low_speed"]
  wheel=report["wheel"]
  head=["## 저속 브레이크 개입 · 원인 미확정","저속 표본 {}개 · 브레이크 입력 {}건".format(slow["samples"],len(slow["events"]))]+[
    "- {t}초 · {title} · {detail}".format(**e) for e in slow["events"]]+["","직선 흔들림 검사 {}구간 · 후보 {}건".format(wheel["checked"],len(wheel["events"])),""]+head
  lines=head+[""]+lines
  if demo:
    lines.insert(0, "**가상 주행 예시 · 실차 기록 아님**")
  for ext, content in ((".report.html",render(rows,report)),(".report.json", json.dumps(report,ensure_ascii=False)),(".report.md","\n".join(lines)+"\n")):
    with tempfile.NamedTemporaryFile(dir=str(path.parent),mode="w",encoding="utf8",delete=False) as tmp:
      tmp.write(content)
    os.replace(tmp.name, str(path.with_suffix(ext)))
  return report


if __name__=="__main__":
  cli=argparse.ArgumentParser()
  cli.add_argument("trip", type=Path)
  cli.add_argument("--labels",type=Path)
  args=cli.parse_args()
  labels=json.loads(args.labels.read_text(encoding="utf-8-sig")) if args.labels else None
  print(write_report(args.trip,labels)["counts"])
