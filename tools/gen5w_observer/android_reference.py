"""Export the exact same short sequence for Android and host comparison."""
from pathlib import Path
import sys
import numpy as np
from io_bridge import Bridge
from video_compare import frames


def reference(root):
  images = np.stack(list(frames(root/"korea.webm", 32, 10, native=True)))
  if len(images) != 32:
    raise ValueError("Truncated sample")
  images.tofile(root/"input.raw")
  for name in ("latest", "dense"):
    model = Bridge(root/(name+".onnx"), False)
    with (root/(name+".ref")).open("wb") as f:
      for image in images:
        model.step(image)
        model.last.tofile(f)


def check(root):
  for name in ("latest", "dense"):
    a, b = [np.fromfile(root/(name+suffix), dtype="<f4").reshape(32, 2580).astype(float)
            for suffix in (".ref", ".f32")]
    if not np.isfinite(b).all():
      raise ValueError(name)
    print(name, "relative_l2", np.linalg.norm(a-b)/np.linalg.norm(a), "max", np.abs(a-b).max())


if __name__ == "__main__":
  {"reference":reference, "check":check}[sys.argv[1]](Path(sys.argv[2]))
