#!/usr/bin/env bash
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
[[ $(uname -m) == aarch64 && -f /EON && -f /VERSION && $(cat /VERSION) == 20 ]] || fail "Expected EON / NEOS 20"
cd "$(dirname "$0")/../.."
root=$(pwd -P)
[[ $root == /data/c2-build-* && -f SConstruct ]] || fail "Use a separate /data/c2-build-* source archive"
live=$(readlink -f /data/openpilot || true)
[[ -n $live && $root != "$live" && $root != "$live/"* ]] || fail "Cannot exclude active checkout"
[[ -r /data/params/d/IsOnroad && $(cat /data/params/d/IsOnroad) == 0 ]] || fail "Offroad state not confirmed"
export PATH="/usr/bin:$PATH" PYTHONPATH="$root:$root/pyextra"
for cmd in clang++ arm-none-eabi-gcc scons capnpc python3; do
  command -v "$cmd" >/dev/null || fail "Missing $cmd"
done
for file in /usr/include/qt /usr/lib/libzmq.a /system/vendor/lib64 /dev/kgsl-3d0; do
  [[ -e $file ]] || fail "Missing $file"
done
python3 -c "import ctypes, numpy, jinja2, capnp, future_fstrings, tqdm; ctypes.CDLL('libdl.so')"
scons -n -j2
scons -j2
for artifact in selfdrive/ui/_ui selfdrive/modeld/_modeld selfdrive/modeld/_dmonitoringmodeld selfdrive/modeld/models/supercombo.thneed; do
  [[ -s $artifact ]] || fail "Missing $artifact"
done
echo "Build completed in $root"
