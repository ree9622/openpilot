"""Deterministic offline replay of C2's real navigation readers. No device or network."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "selfdrive/navi"))
import navi_app as live
import navi_safety as saved


def evaluate():
  rows = []

  def check(group, case, expected, observed):
    rows.append(dict(group=group, case=case, expected=expected, observed=observed, match=observed == expected))

  def feed(s, seq, data, now=0, sim=False, active=True):
    s.feed(dict(source="naver-map", simulation=sim,
                navi_state=dict(instance_id="offline", sequence=seq, active=active),
                rgdata=dict(vpPosPointLat=36, vpPosPointLon=128, **data)), now)

  def read(s, now):
    d = live.snapshot([s], None, now, False)[1]
    return [d.get("cameraDistance", 0), d.get("cameraSpeedLimit", 0),
            d.get("sectionControl", False), d.get("bumpDistance", 0)]

  empty = [0, 0, False, 0]
  for kind, label, prefix in [(1, "고정식", "nSdi"), (3, "구간단속", "nSdi"), (22, "방지턱", "nSdiPlus")]:
    s = live.Session("127.0.0.1", 0)
    for i, d in enumerate([600, 340, 190, 95, 30, 5, 0]):
      data = {prefix+"Type":kind, prefix+"Dist":d, prefix+"SpeedLimit":60} if d else {}
      feed(s, i, data, i)
      target = [0, 0, False, d] if kind == 22 else [d, 60, kind == 3, 0]
      check(label, str(d)+"m", target if d else empty, read(s, i))

  cases = [
    ("구간과 방지턱", dict(nSdiBlockType=1,nSdiBlockSpeed=70,nSdiBlockDist=3000,
                         nSdiPlusType=22,nSdiPlusDist=70), [3000,70,True,70]),
    ("가까운 단속 우선", dict(nSdiType=1,nSdiDist=400,nSdiSpeedLimit=80,
                         nSdiPlusType=1,nSdiPlusDist=150,nSdiPlusSpeedLimit=50), [150,50,False,0]),
    ("경고와 일반 제한속도 분리", dict(nRoadLimitSpeed=60), empty),
    ("제한속도 누락", dict(nSdiType=1,nSdiDist=90), empty),
    ("거리 누락", dict(nSdiType=1,nSdiSpeedLimit=60), empty),
    ("종류 미상", dict(nSdiType=999,nSdiDist=80,nSdiSpeedLimit=60), empty),
    ("비정상 속도", dict(nSdiType=1,nSdiDist=80,nSdiSpeedLimit=220), empty),
    ("음수 거리", dict(nSdiType=1,nSdiDist=-10,nSdiSpeedLimit=60), empty),
    ("소수 단속 종류", dict(nSdiType=1.5,nSdiDist=80,nSdiSpeedLimit=60), empty),
    ("정지에 가까운 제한값", dict(nSdiType=1,nSdiDist=80,nSdiSpeedLimit=1), empty),
    ("먼 방지턱 제외", dict(nSdiType=22,nSdiDist=1100), empty)]
  for label, data, target in cases:
    s = live.Session("127.0.0.1", 0)
    feed(s, 1, data)
    check("복합·예외", label, target, read(s, 0))

  s = live.Session("127.0.0.1", 0)
  camera = dict(nSdiType=1,nSdiDist=140,nSdiSpeedLimit=60)
  feed(s, 3, camera)
  feed(s, 2, {}, 0.2)
  check("시간", "역순 자료 무시", [140,60,False,0], read(s, 0.2))
  check("시간", "통신 만료", empty, read(s, 4.1))
  feed(s, 4, camera, 5, sim=True)
  check("시간", "모의주행 제외", empty, read(s, 5))
  feed(s, 5, camera, 6, active=False)
  check("시간", "경로 종료", empty, read(s, 6))
  feed(s, 6, camera, 7)
  check("시간", "재연결", [140,60,False,0], read(s, 7))

  # Independent synthetic ground truth. A parallel road is not on our route.
  for label, forward, lateral, bearing, accuracy, kind, expected in [
      ("같은 도로", 120, 0, 0, 2, 1, "단속"),
      ("방지턱", 45, 0, 0, 2, 22, "방지턱"),
      ("진행 반대", 120, 0, 180, 2, 1, "없음"),
      ("통과 뒤", -15, 0, 0, 2, 1, "없음"),
      ("옆 도로 12m", 120, 12, 0, 2, 1, "없음"),
      ("옆 도로 6m", 120, 6, 0, 2, 1, "없음"),
      ("고가 아래 겹친 도로", 120, 0, 0, 2, 1, "없음"),
      ("위치 오차 큼", 120, 0, 0, 12, 1, "없음"),
      ("북쪽 각도 경계", 120, 0, 359, 2, 1, "단속"),
      ("진입 방향 다름", 120, 0, 45, 2, 1, "없음")]:
    point = dict(source="naver-map",lat=36+forward/111195,lon=128+lateral/(111195*math.cos(math.radians(36))),
                 heading=bearing,kind=kind,limit=60)
    limit, dist, bump = saved.nearby(saved.load_points([point]), 36, 128, 0, accuracy, 15)
    check("저장 좌표", label, expected, "단속" if dist else "방지턱" if bump else "없음")
  return rows


if __name__ == "__main__":
  rows = evaluate()
  print(json.dumps(rows, ensure_ascii=False, indent=2))
  sys.exit(int(any(not row["match"] for row in rows)))
