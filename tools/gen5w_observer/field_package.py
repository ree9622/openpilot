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
  for name in ("public_torque.py", "torque_replay.py", "REVIEW23.md", "REVIEW21.md", "UPGRADE.md", "CUSTOM.md", "ROAD19.md", "CAR.md", "car_setup.py", "device_snapshot.py", "curve_lab.py", "curve_lab.html", "STEERING.md", "camera_sim.py", "camera_sim.html", "trip_stress.py", "TRIP.md", "FIELD.md", "ROAD.md", "DIRECT.md", "field_run.py", "field_sim.py", "drive_report.py",
               "direct.py", "direct_setup.py", "auto_update.py", "road_join.py", "road_direction.py",
               "field_build.py", "camera_index.py", "camera_download.py"):
    files[name] = (BASE/name).read_bytes()
  files["Observer.apk"]=(BASE/"out/bridge/Observer.apk").read_bytes()
  for name in ("Observer.apk","device_snapshot.py"):
    hashes[name]=hashlib.sha256(files[name]).hexdigest()
  files["START.cmd"] = (b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\n'
                        b'python -X utf8 field_run.py\r\npause\r\n')
  files["START-BOTH.cmd"] = files["START.cmd"].replace(b"field_run.py", b"field_run.py --both")
  files["catalog.json"]=(db.parent/"catalog.json").read_bytes()
  if json.loads(files["catalog.json"])["sha"]!=hashes["field.db"]:
    raise ValueError("catalogue and field.db differ")
  for name in ("direct.py","drive_report.py"):
    hashes[name]=hashlib.sha256(files[name]).hexdigest()
  files["checksums.json"]=json.dumps(hashes,sort_keys=True).encode()
  files["INSTALL-GEO.cmd"]=files["START.cmd"].replace(b"field_run.py",b"-m pip install --target geo pyproj==3.8.0 pyogrio==0.13.0 shapely==2.2.0 numpy")
  for command, script in (("CAR-START","car_setup.py"),("PAIR","direct_setup.py pair"),("SYNC","direct_setup.py sync"),
                          ("UPDATE","auto_update.py"),("GET-REPORT","direct_setup.py report")):
    files[command+".cmd"] = files["START.cmd"].replace(b"field_run.py",script.encode())
  with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as archive:
    for name, data in files.items():
      archive.writestr(name, data)


if __name__ == "__main__":
  make(Path(sys.argv[1]), Path(sys.argv[2]))
