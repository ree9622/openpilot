"""Package local benchmark files for the user's own offline test device."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

from device_bench import verify_files


def build(lab, target):
  src=Path(__file__).resolve().parent
  m=lab/"mnn"
  arm=next(m.glob("mnn_*_android_*/arm64-v8a"))
  target.mkdir()
  mapping={"linear8.onnx":lab/"minilab/linear8.onnx","point8.onnx":lab/"minilab/aux/point8.onnx",
           "ort":lab/"mem23-arm64-v8a","paired":lab/"pair23-arm64-v8a",
           "c2.onnx":src.parents[1]/"selfdrive/modeld/models/supercombo.onnx","hybrid":m/"replay-mnn",
           "libonnxruntime.so":lab/"ort20/jni/arm64-v8a/libonnxruntime.so",
           **{n:arm/n for n in ("libMNN_CL.so","libMNN.so","libc++_shared.so")},
           **{n:lab/n for n in ("input.raw","latest.ref","latest.onnx")},
           **{n:m/n for n in ("fp.onnx","vision.mnn","policy.onnx")}}
  digests={}
  for name,path in mapping.items():
    shutil.copyfile(path,target/name)
    digests[name]=hashlib.sha256(path.read_bytes()).hexdigest()
  (target/"manifest.json").write_text(json.dumps(digests,indent=2))
  verify_files(target)
  for name in ("device_bench.py","BENCH.md"):
    shutil.copyfile(src/name,target/name)
  for name in ("MNN-LICENSE.txt","ORT-LICENSE.txt","ORT-NOTICES.txt","OPENPILOT-LICENSE.txt","NDK-NOTICE.txt"):
    shutil.copyfile(m/name,target/name)
  (target/"START.cmd").write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\npython -X utf8 device_bench.py\r\npause\r\n')
  (target/"PAIRED.cmd").write_bytes((target/"START.cmd").read_bytes().replace(b"bench.py",b"bench.py --paired"))
  with zipfile.ZipFile(target.with_suffix(".zip"),"x",compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
    for path in target.iterdir():
      z.write(path,path.name)


if __name__=="__main__":
  build(Path(sys.argv[1]),Path(sys.argv[2]))
