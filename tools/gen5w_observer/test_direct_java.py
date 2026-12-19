"""Exercise production Android discovery and handshake methods with a JVM and loopback C2."""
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


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
class JavaPairing(unittest.TestCase):
  def test_exchange(self):
    with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as server:
      root=Path(temp)
      server.bind(("127.0.0.1",0))
      server.setblocking(False)
      main=Path("bridge/Main.java").read_text(encoding="utf8")
      methods=main[main.index("  void handshake("):main.index("  void observe(")]
      # Keep test traffic exclusively on loopback even if the reply times out.
      methods=methods.replace("39743",str(server.getsockname()[1])).replace("255.255.255.255","127.0.0.1")
      code="""import java.io.*;
import java.net.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.security.MessageDigest;
class DirectSmoke {
""" + methods + """
public static void main(String... args) throws Exception {
 Mac mac=Mac.getInstance("HmacSHA256");
 mac.init(new SecretKeySpec(new BufferedReader(new InputStreamReader(System.in)).readLine().getBytes("US-ASCII"),"HmacSHA256"));
 try(DatagramSocket sock=new DatagramSocket()){
 String sk=discover(sock,mac,"127.0.0.1");
 mac.init(new SecretKeySpec(sk.getBytes("US-ASCII"),"HmacSHA256"));
 new DirectSmoke().handshake(sock,mac);
 String[] m={"obs1 "+System.currentTimeMillis()+" 2 aa ev=4 aa_side=2 aa_d=123","ping "+System.currentTimeMillis(),"end"};
 for(String txt:m){byte[] b=NavProbe.sign(mac,txt); sock.send(new DatagramPacket(b,b.length));}
 }
}
}"""
      (root/"DirectSmoke.java").write_text(code,encoding="utf8")
      subprocess.run(["javac","-encoding","UTF-8","-d",temp,"NavProbe.java",str(root/"DirectSmoke.java")],
                     check=True,timeout=30)
      key=secrets.token_hex(32).encode()
      (root/"pair.key").write_bytes(key)
      (root/"enabled").touch()
      src=root/"data.csv"
      src.write_text("시도명,위도,경도,도로노선방향,도로노선명,제한속도,단속구분,단속구간위치구분\n"
                     "가상,37.001,127,01,테스트로,60,01,\n",encoding="utf8")
      build(src,root/"field.db")
      th=threading.Thread(target=serve,args=(root,server,lambda:lambda:(37.,127.,0.,5),True),daemon=True)
      th.start()
      try:
        subprocess.run(["java","-cp",temp,"DirectSmoke"],input=key+b"\n",check=True,timeout=12)
        th.join(3)
        self.assertFalse(th.is_alive())
        lines=next((root/"records").glob("*.jsonl")).read_text().splitlines()
        self.assertEqual(json.loads(lines[-1])["summary"]["turns"],1)
        self.assertIn('"maneuver": "right"', "".join(lines))
      finally:
        (root/"enabled").unlink()
        th.join(1)
