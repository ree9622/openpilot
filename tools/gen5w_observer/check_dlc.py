"""Run just the repository's DLC reader without importing hardware drivers."""
import ast
from pathlib import Path
import struct
import sys
import zipfile
import numpy as np


def reader():
  path = Path(__file__).resolve().parents[2] / "selfdrive/modeld/thneed/weights_fixup.py"
  tree = ast.parse(path.read_text(encoding="utf8"))
  tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "load_dlc_weights"]
  scope = dict(zipfile=zipfile, np=np, struct=struct)
  exec(compile(tree, str(path), "exec"), scope)
  return scope["load_dlc_weights"]


if __name__ == "__main__":
  load = reader()
  for filename in sys.argv[1:]:
    path = Path(filename)
    print(path.name, path.stat().st_size, end=" ")
    try:
      weights = load(path)
      print("weight groups:", len(weights))
    except (AssertionError, KeyError, ValueError, struct.error, zipfile.BadZipFile) as error:
      print("incompatible:", type(error).__name__, str(error))
