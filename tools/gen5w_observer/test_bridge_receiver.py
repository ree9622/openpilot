import hashlib
import hmac
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from observe import PORT


class ResponseTests(unittest.TestCase):
  def test_pair_reply_only(self):
    for script in ("observe.py","bridge_receiver.py"):
      with tempfile.TemporaryDirectory() as tmp,socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
        path=Path(tmp)
        key=os.urandom(32).hex()
        pair=path/"pair"
        pair.write_text("127.0.0.1\n"+key+"\n")
        def signed(seq,kind):
          body=f"obs1 {int(time.time()*1000)} {seq} {kind}".encode("ascii")
          return body+hmac.new(key.encode(),body,hashlib.sha256).digest()
        with subprocess.Popen([sys.executable,str(Path(__file__).with_name(script)),str(pair),
                               "--out",str(path/"record"),"--seconds","1"],stdout=subprocess.PIPE) as p:
          self.assertEqual(p.stdout.readline().strip(),b"ready")
          client.settimeout(.25)
          packet=signed(1,"ready")
          for msg in (packet[:-1],packet,packet,signed(2,"warning warndist=40")):
            client.sendto(msg,("127.0.0.1",PORT))
            if msg==packet and script=="bridge_receiver.py" and not hasattr(self,"answered"):
              self.assertEqual(client.recv(64),hmac.new(key.encode(),b"ack "+packet,hashlib.sha256).digest())
              self.answered=True
            else:
              with self.assertRaises(socket.timeout):client.recv(64)
          self.assertEqual(p.wait(timeout=4),0)
