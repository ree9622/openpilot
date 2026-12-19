"""Fetch the public portal's standard download, using its published column list."""
import argparse
import csv
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

SOURCE = "https://www.data.go.kr/data/15028200/standard.do"


def fetch(endpoint, **params):
  url = "https://www.data.go.kr/download/" + endpoint + ".json?" + urlencode(params, doseq=True)
  with urlopen(url, timeout=55) as response:
    return json.load(response)


def download(target):
  header = fetch("columList", pk=15028200, ext="CSV")
  cols = header["columList"]
  total = int(header["totalCount"])
  if total < 1 or "카메라" not in header["fileName"]:
    raise ValueError("Unexpected feed")
  table = header["tableVO"]
  tmp = tempfile.NamedTemporaryFile(dir=str(target.parent), mode="w", encoding="utf-8-sig",
                                    newline="", delete=False)
  try:
    with tmp:
      writer = csv.writer(tmp)
      writer.writerow([c["columNm"] for c in cols])
      for offset in range(0, total, 10000):
        rows = fetch("standard", publicDataPk=15028200, colNmList=table["colNmList"],
                     totalCount=total, svcTableNm=table["svcTableNm"], perPage=10000,
                     page=1 + offset // 10000)
        if not isinstance(rows, list) or len(rows) != min(10000, total-offset):
          raise ValueError("Incomplete page")
        for row in rows:
          writer.writerow([row.get(c["columCode"]) for c in cols])
    os.replace(tmp.name, str(target))
  finally:
    if os.path.exists(tmp.name):
      os.unlink(tmp.name)
  return total


if __name__ == "__main__":
  parser = argparse.ArgumentParser()
  parser.add_argument("target", type=Path)
  print(download(parser.parse_args().target))
