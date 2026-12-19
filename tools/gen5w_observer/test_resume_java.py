"""Run saved-session Android network logic against a real local UDP receiver."""
import json
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

from direct import serve
from field_build import build


class Drop:
  def __init__(self, sock):
    self.sock = sock
    self.pings = 0
    self.sessions = 0
    self.responses = 0

  def recvfrom(self, n):
    data,peer = self.sock.recvfrom(n)
    if data.startswith(b"ping "):
      self.pings += 1
      if self.sessions==1 and self.pings>1:
        raise BlockingIOError()
    if data.startswith(b"end") and self.sessions==1:
      raise BlockingIOError()
    return data,peer

  def sendto(self, data, peer):
    if data.startswith(b"offer "):
      self.sessions += 1
    else:
      self.responses += 1
    return self.sock.sendto(data,peer)


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"),"JDK required")
class Resume(unittest.TestCase):
  def test_blackout(self):
    with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
      root=Path(temp)
      sock.bind(("127.0.0.1",0))
      sock.setblocking(False)
      proxy=Drop(sock)
      main=Path("bridge/Main.java").read_text(encoding="utf8")
      methods=main[main.index("  void handshake("):main.index("  void observe(")]
      methods=methods.replace("39743",str(sock.getsockname()[1])).replace("255.255.255.255","127.0.0.1")
      java="""import java.io.*;
import java.net.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.security.MessageDigest;
class ResumeSmoke {
"""+methods+"""
 public static void main(String[] args) throws Exception {
   String key=new BufferedReader(new InputStreamReader(System.in)).readLine();
   new ResumeSmoke().maintain("127.0.0.1",key,new Feed(){
     boolean active=true;
     public boolean running(){return active;}
     public void status(String text){
       System.out.println(text);
       if(text.startsWith("재접속 확인"))active=false;
     }
     public String next(){return null;}
   });
 }
}"""
      (root/"ResumeSmoke.java").write_text(java,encoding="utf8")
      subprocess.run(["javac","-encoding","UTF-8","-d",temp,"NavProbe.java",str(root/"ResumeSmoke.java")],check=True,timeout=30)
      key=secrets.token_hex(32).encode()
      (root/"pair.key").write_bytes(key)
      (root/"enabled").touch()
      src=root/"input.csv"
      src.write_text("시도명,위도,경도,도로노선방향,도로노선명,제한속도,단속구분,단속구간위치구분\n가상,37.001,127,01,테스트로,60,01,\n",encoding="utf8")
      build(src,root/"field.db")
      def receiver():
        for _ in range(2):
          serve(root,proxy,lambda:lambda:"no_fix",True)
      th=threading.Thread(target=receiver,daemon=True)
      th.start()
      try:
        subprocess.run(["java","-Dfile.encoding=UTF-8","-cp",temp,"ResumeSmoke"],input=key+b"\n",check=True,timeout=82)
        th.join(4)
        self.assertFalse(th.is_alive())
        reports=[json.loads(p.read_text().splitlines()[-1])["summary"] for p in (root/"records").glob("*.jsonl")]
        self.assertEqual(sorted(s["end_reason"] for s in reports),["sender","timeout"])
        self.assertEqual(proxy.pings,4)
        self.assertEqual(proxy.responses,3)
        self.assertEqual(sum(s.get("gap",0) for s in reports),1)
      finally:
        (root/"enabled").unlink()
        th.join(2)
