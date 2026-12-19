import hashlib
import hmac
import socket
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from field_gps import turn_receiver
from road_direction import angle, arrows, direction


class RoadAuto(unittest.TestCase):
  def test_text(self):
    self.assertEqual(arrows("도로(가교차로←나삼거리)"), ("나삼거리","가교차로"))
    self.assertEqual(arrows("도로(가교차로->나삼거리)"), ("가교차로","나삼거리"))
    self.assertEqual(arrows("양방향(가교차로→나삼거리)"), (None,None))
    self.assertEqual(arrows("가→나→다"), (None,None))
    self.assertEqual(angle(359, 1), 2)

  def test_cluster(self):
    db = sqlite3.connect(":memory:")
    db.execute("create table nodes(name,x,y)")
    db.executemany("insert into nodes values(?,?,?)", [("가삼거리",0,-200),("나사거리",5,210),("나사거리",-5,190)])
    self.assertEqual(direction(db,"가삼거리→나사거리",0,0,[1,359,180]),(0,2))
    self.assertEqual(direction(db,"가삼거리→나사거리",0,0,[180]),(None,0))
    db.execute("insert into nodes values('나사거리',0,-1000)")
    self.assertEqual(direction(db,"가삼거리→나사거리",0,0,[0,180]),(0,1))
    db.close()

  def test_handshake(self):
    with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
      path=Path(temp)/"pair"
      key=b"a"*64
      path.write_text("127.0.0.1\n"+key.decode()+"\n")
      client.settimeout(1)
      with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1",0))
        port=probe.getsockname()[1]
      with patch("observe.PORT",port):
        poll=turn_receiver(path)
      def send(seq, data):
        raw=("obs1 %d %d %s"%(int(time.time()*1000),seq,data)).encode()
        packet=raw+hmac.new(key,raw,hashlib.sha256).digest()
        client.sendto(packet,("127.0.0.1",port))
        return packet
      for attempt in range(2):
        packet=send(1,"ready")
        self.assertEqual(len(list(poll())), int(attempt==0))
        self.assertEqual(client.recv(33), hmac.new(key,b"ack "+packet,hashlib.sha256).digest())
      send(2,"aa ev=4 aa_side=2 aa_d=200")
      self.assertEqual(list(poll())[0]["maneuver"],"right")
      send(2,"aa ev=4 aa_side=1")
      self.assertEqual(list(poll()),[])
      poll.close()
