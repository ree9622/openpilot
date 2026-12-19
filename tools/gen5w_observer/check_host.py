"""Run in a clean Windows git archive with the prepared c2-build-lab environment."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT.parent / "c2-build-lab"
BIN = Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/windows-x86_64/bin"
os.environ.update(ANDROID_ROOT="/system", ANDROID_DATA="/data", PYTHONUTF8="1",
                  PATH=f"{Path(sys.executable).parent};{BIN};C:/Program Files/Git/usr/bin;{os.environ['PATH']}")


def run(*args):
    subprocess.run(args, check=True)


def edit(path, old, new):
    p = Path(path)
    data = p.read_text(encoding="utf8")
    if data.count(old) != 1:
        raise ValueError(path + ": build rules changed")
    p.write_text(data.replace(old, new), encoding="utf8")


def check():
    run(sys.executable, "-m", "compileall", "-q", ".")
    tools = "platform='posix', tools=['gcc','g++','gnulink','ar','gas',"
    edit("SConstruct", """subprocess.check_output(["uname", "-m"], encoding='utf8').rstrip()""", '"aarch64"')
    edit("SConstruct", 'tools=["default",', tools)
    edit("panda/board/SConscript", 'if not os.path.exists("/EON"):', "if False:")
    edit("panda/board/SConscript", 'project_env = Environment(', "project_env = Environment(" + tools + "],")
    edit("cereal/SConscript", '"/usr/lib"', '"' + (LAB / "zmq-build/lib").as_posix() + '"')
    run(sys.executable, "-m", "SCons", "-n", "-j2", "--no-thneed")
    flags = ["--target=aarch64-linux-android24", "-mcpu=cortex-a57", "-std=c++17", "-fPIC",
             "-DQCOM", "-D_USING_LIBCXX", "-DKS_STR_ENCODING_NONE", "-I.", "-Ithird_party",
             "-Ithird_party/json11", "-Ithird_party/kaitai", "-I" + str(LAB / "libzmq/include")]
    flags += ["-Ithird_party/android_" + s + "/include" for s in ("frameworks_native", "system_core", "hardware_libhardware")]
    sources = ["selfdrive/controls/lib/cluster/fastcluster.cpp", "third_party/json11/json11.cpp",
               "third_party/qrcode/QrCode.cc", "third_party/kaitai/kaitaistream.cpp"]
    sources += ["selfdrive/common/" + s + ".cc" for s in ("watchdog", "gpio", "util", "i2c", "params")]
    for src in sources:
        extra = ["-Dlog_id_t_defined", "-include", "android/log.h", "-Wno-inconsistent-missing-override"] if src.endswith("params.cc") else []
        run("clang++.exe", *flags, *extra, "-c", src, "-o", Path(src).name + ".o")
    run("clang++.exe", flags[0], "-shared", "fastcluster.cpp.o", "-o", "libfastcluster.so")
    run("llvm-readelf.exe", "-h", "libfastcluster.so")
    print("Compiled", len(sources), "Android ARM64 sources")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        bundle = Path(tmp) / "snapshot.tar"
        run("git", "-C", ROOT, "archive", "-o", bundle, "HEAD")
        os.chdir(tmp)
        try:
            with tarfile.open(bundle) as archive:
                links = [m for m in archive if m.issym()]
                archive.extractall(members=[m for m in archive if m.isfile() or m.isdir()], filter="data")
                for link in links:
                    dest = Path(link.name)
                    src = (dest.parent / link.linkname).resolve()
                    if not src.is_relative_to(Path(tmp)) or not dest.resolve().is_relative_to(Path(tmp)):
                        raise ValueError(link.name)
                    (shutil.copytree if src.is_dir() else shutil.copyfile)(src, dest)
            check()
        finally:
            os.chdir(ROOT)
