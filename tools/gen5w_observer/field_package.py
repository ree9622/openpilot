"""Assemble the laptop package, excluding keys, histories and private pairing files."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

from field_run import FILES, BASE


def make(db, out):
  files = {name: (db if name == "field.db" else BASE/name).read_bytes() for name in FILES}
  hashes = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
  files["checksums.json"] = json.dumps(hashes, sort_keys=True).encode()
  for name in ("FIELD.md", "ROAD.md", "field_run.py", "field_sim.py"):
    files[name] = (BASE/name).read_bytes()
  files["START.cmd"] = (b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\n'
                        b'python -X utf8 field_run.py\r\npause\r\n')
  files["START-BOTH.cmd"] = files["START.cmd"].replace(b"field_run.py", b"field_run.py --both")
  with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as archive:
    for name, data in files.items():
      archive.writestr(name, data)


if __name__ == "__main__":
  make(Path(sys.argv[1]), Path(sys.argv[2]))
