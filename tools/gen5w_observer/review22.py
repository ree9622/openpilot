"""Standalone public replay report with original time series, no online resources."""
import csv
import sys
import zipfile
from html import escape
from pathlib import Path
from statistics import median


def table(titles,rows):
  def line(tag,values):
    return "<tr>"+"".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in values)+"</tr>"
  return "<div><table>"+line("th",titles)+"".join(line("td",r) for r in rows)+"</table></div>"


def plot(series):
  lo=min(map(min,series))
  hi=max(map(max,series))
  parts=['<svg viewBox="0 0 760 155" role="img" aria-label="가로축은 경과 시간, 세로축은 관측값">']
  for y in (15,75,135):
    parts.append(f'<path stroke="#dbe4ea" d="M60 {y}h680"/><text x="0" y="{y+5}">{hi-(hi-lo)*(y-15)/120:.2f}</text>')
  for color,values in zip(("#006b78","#be5020","#7961b0"),series):
    pts=" ".join(f"{60+680*i/(len(values)-1):.1f},{15+120*(hi-v)/max(hi-lo,1e-9):.1f}" for i,v in enumerate(values))
    parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{pts}"/>')
  return "".join(parts)+f'<text x="60" y="154">0초</text><text x="690" y="154">{(len(values)-1)/10}초</text></svg>'


def main(src,out):
  def read(name):
    with (out/(name+".csv")).open(encoding="utf-8-sig") as f:
      return list(csv.DictReader(f))
  groups=read("CONDITIONS")
  roads=read("ADMIN")
  shake=read("SHAKE")
  lag=[r for r in read("LAG") if r["판정"]=="일치"]
  swings=sorted((r for r in shake if r["판정"]=="검토"),key=lambda r:-float(r["잔차 실효각"]))
  delay=median(int(r["각도 기반 시차"]) for r in lag)
  candidates=[r for r in roads if r["새 판정"].startswith("추가")]
  page=['''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>콤마 2 · 공개 주행 검토</title><style>
body{margin:0 auto;padding:22px;max-width:920px;background:#f3f6f8;color:#142e40;font:16px/1.65 system-ui;word-break:keep-all}
h1{font-size:clamp(24px,4vw,38px)}h2{margin-top:40px}div{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #dbe4ea}th{background:#16374a;color:white}
article,table{background:white}article{margin:16px 0;padding:16px;border-radius:12px}
svg{width:100%;margin-top:12px}text{font-size:13px;fill:#526276}b,a{color:#006b78}small{color:#526276}
</style><small>콤마 2　/　공개 기록 분석　2.2</small><h1>속도와 곡률에 따른 조향 비교</h1>
<p>기아 케이파이브 공개 기록 · 같은 표본에서 토크 학습만 비교했습니다. 음수는 기록된 명령과의 차이가 줄었다는 뜻입니다. 실제 차량의 성능 개선을 입증하지 않습니다.</p>
<p>속도는 시속 킬로미터, 곡률은 반경을 킬로미터로 나타낸 값의 역수입니다. 각 범위의 윗값은 다음 구간에 포함됩니다.</p>''']
  page.append(table(["속도","목표 곡률","구간","표본","변화율","판정"],
    [[*list(r.values())[:4],f'{100*float(r["변화"])/float(r["기본"]):+.3f}%' if r["기본"] else "—",r["판정"]] for r in groups]))
  page.append(f'<h2>방향 단서 {len(candidates)}건</h2><p>앞뒤 경로가 서로 다른 행정구역을 통과하는지 대조했습니다. 반대 단서는 검토 대상입니다. 단속 색인은 유지했습니다.</p>')
  page.append(table(["색인","도로","설치 설명","행정구역 단서"],[[r[k] for k in ("색인","도로","설치","단서")] for r in candidates]))
  page.append(f'<h2>핸들 흔들림 검토 {len(swings)}건</h2><p>직선에 가까운 10초 구간 중 반복 변화가 큰 후보입니다. 그래프는 원래 핸들 각도이며 단위는 도입니다. 세로축 범위는 그림마다 다릅니다.</p>')
  with zipfile.ZipFile(src) as z:
    names={Path(n).stem:n for n in z.namelist()}
    def chart(r,cols,n):
      i=round(float(r["시작 초"])*10)
      data=list(csv.DictReader(z.read(names[r["구간"]]).decode().splitlines()))[i:i+n]
      return plot([[float(v[k]) for v in data] for k in cols])
    for r in swings:
      page.append('<article><b>구간 {구간} · {시작 초}초부터</b>　평균 시속 {평균 시속}㎞ · 잔차 실효각 {잔차 실효각}° · 방향 전환 {방향 전환}회'.format(**r)+chart(r,["steeringAngleDeg"],100)+'</article>')
    page.append(f'<h2>횡가속도 추종 시차</h2><p>두 관측값이 0.1초 이내로 일치한 {len(lag)}개 구간에서 중앙값은 {delay}밀리초입니다. 조향기 설정값으로 사용할 수 없습니다.</p>')
    r=max((r for r in lag if int(r["각도 기반 시차"])==delay),key=lambda r:float(r["상관"]))
    page.append('<article>구간 {구간} · {시작 초}초부터 · 횡가속도 m/s²<br><b>목표</b>　<span style="color:#be5020">조향각 기반</span>　<span style="color:#7961b0">위치 추정 기반</span>'.format(**r)+chart(r,["latAccelDesired","latAccelSteeringAngle","latAccelLocalizer"],200)+'</article>')
  page.append('<a href="REVIEW22.md">측정 기준과 한계</a></html>')
  (out/"REVIEW.html").write_text("\n".join(page),encoding="utf8")


if __name__=="__main__":
  main(*map(Path,sys.argv[1:]))
