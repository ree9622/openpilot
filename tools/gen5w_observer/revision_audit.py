"""Compare all tracked blobs, file modes and submodule pointers without a checkout."""
import csv
import subprocess
import sys
from collections import Counter
from pathlib import Path


def git(*args):
  return subprocess.check_output(["git","-C",str(Path(__file__).resolve().parents[2]),*args])


def tree(rev):
  items={}
  for row in git("ls-tree","-rz",rev).split(b"\0"):
    if row:
      meta,path=row.split(b"\t",1)
      items[path.decode()]=meta.decode()
  return items


def group(p):
  for pattern,title in [("tools/gen5w_observer/","진단"),("selfdrive/car/","차량 연동"),
      ("selfdrive/controls/","제어"),("cereal/","통신 형식"),("selfdrive/ui/","화면"),
      ("selfdrive/navi/","내비"),("selfdrive/manager/","시작 및 빌드"),
      ("selfdrive/assets/","앱과 자원"),("selfdrive/loggerd/","기록 관리")]:
    if p.startswith(pattern):
      return title
  return "기타"


def audit(old,new,folder):
  old,new=[git("rev-parse",r+"^{commit}").decode().strip() for r in (old,new)]
  common=git("merge-base",old,new).decode().strip()
  a,b,c=map(tree,(old,new,common))
  kinds,areas,changes=Counter(),Counter(),Counter()
  folder.mkdir(exist_ok=True,parents=True)
  with (folder/"FILES.csv").open("w",encoding="utf-8-sig",newline="") as out:
    w=csv.writer(out)
    w.writerow(["경로","분류","상태","공통 조상과 비교","보관본 모드 및 식별자","개발판 모드 및 식별자"])
    for p in sorted(set(a)|set(b)):
      if a.get(p)==b.get(p):
        kinds["동일"]+=1
        continue
      kind="추가" if p not in a else "제거" if p not in b else "변경"
      change="개인판만 변경" if b.get(p)==c.get(p) else "개발판만 변경" if a.get(p)==c.get(p) else "양쪽 변경"
      kinds[kind]+=1
      areas[group(p)]+=1
      changes[change]+=1
      w.writerow([p,group(p),kind,change,a.get(p,""),b.get(p,"")])
  with (folder/"CHANGES.patch").open("wb") as file:
    file.write(git("diff","--no-ext-diff","--no-renames","--no-textconv",old,new,"--"))
  print(old,new,common,len(a),len(b),kinds,areas,changes)


if __name__=="__main__":
  audit(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
