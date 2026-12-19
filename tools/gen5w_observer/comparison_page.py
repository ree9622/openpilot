"""Build the self-contained offline review from the three result files."""
import csv
import json
import sys
from pathlib import Path


def build(folder):
  def read(name):
    with (folder/name).open(encoding="utf-8-sig") as f:
      return list(csv.reader(f))[1:]
  data=json.loads((folder/"examples.json").read_text(encoding="utf8"))
  data["personal"]=read("PERSONAL.csv")
  data["torque"]=read("TORQUE.csv")
  page=Path(__file__).with_name("comparison.html").read_text(encoding="utf-8-sig")
  (folder/"REVIEW.html").write_text(page.replace("__DATA__",json.dumps(data).replace("<","\\u003c")),encoding="utf8")


if __name__=="__main__":
  build(Path(sys.argv[1]))
