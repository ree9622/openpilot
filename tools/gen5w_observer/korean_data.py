"""Read only regular validation samples from pinned public archives."""
import hashlib
from pathlib import Path
import re
import sys
import tarfile

HASHES={"lane2":"260ae36d31ec4c75f591861a24f28af84ac5913a3f9dca87cd51a534e59146d5",
        "c_l2":"e7a90351e29e0d91682b40866252170ff3e6e382d82dccb70046cd91a2630139"}


def unpack(root,name,train=False):
  p=root/(name+".tar.gz")
  h=hashlib.sha256()
  with p.open("rb") as f:
    for buf in iter(lambda:f.read(2**20),b""): h.update(buf)
  if h.hexdigest()!=HASHES[name]: raise ValueError("archive")
  split="train" if train else "val"
  dest=root/"aux/train" if train else root/name
  dest.mkdir(parents=True,exist_ok=True)
  seen=set()
  with tarfile.open(p,"r|gz") as t:
    for entry in t:
      if not entry.isfile() or not re.fullmatch(rf"(?:[\w.-]+/)*(?:images|labels)/{split}/[\w-]+\.(?:jpg|json|txt)",entry.name): continue
      filename=Path(entry.name).name
      if filename in seen or entry.size>5000000: raise ValueError(filename)
      seen.add(filename)
      (dest/filename).write_bytes(t.extractfile(entry).read())
  print(name,len(seen))


if __name__=="__main__":
  unpack(Path(sys.argv[1]),sys.argv[2],"--train" in sys.argv)
