import unittest
import numpy as np
from admin_review import assess
from public_steering import lag, shake, windows
from torque_conditions import bucket, summarize


class Conditions(unittest.TestCase):
  def test_bucket(self):
    data=np.zeros((4,7))
    data[:,1]=[15,20,25,32]
    data[:,5]=data[:,1]**2*np.array([0,-.0006,.0011,.0023])
    self.assertEqual(list(dict(bucket(data,np.ones((4,2))))),[0,5,10,15])

  def test_sparse(self):
    self.assertEqual(summarize([(300,10,9)]*5)[-1],"자료 부족")
    self.assertEqual(summarize([(300,10,9)]*40)[-1],"개선 후보")

  def test_admin(self):
    def check(a,b):
      return assess("진안→장계",(a,b),(set(),set()),"보류","연결 지명 미확인")[0]
    self.assertEqual(check({"진안"},{"장계"}),"추가 정방향 단서")
    self.assertEqual(check({"장계"},{"진안"}),"추가 역방향 단서")
    self.assertEqual(check({"진안"},{"진안"}),"유지")
    self.assertEqual(check({"진안","장계"},{"다른곳"}),"상충 재검토")
    self.assertEqual(check(set(),{"장계"}),"경로 부족")

  def test_gaps(self):
    data=np.ones((200,7))
    data[:,0]=np.arange(200)/10
    data[:,1]=20
    self.assertEqual(len(list(windows(data,100))),2)
    data[22,6]=0
    data[103,0]+=.2
    self.assertEqual(len(list(windows(data,100))),0)

  def test_lag(self):
    x=np.random.default_rng(22).normal(size=200)
    self.assertEqual(lag(x,np.roll(x,3))[0],300)
    self.assertEqual(lag(x,np.roll(x,-2))[0],-200)
    self.assertIsNone(lag(x,np.zeros(200)))
    self.assertIsNone(lag(x,np.roll(x,10)))

  def test_sway(self):
    t=np.arange(100)/10
    v=np.full(100,20)
    self.assertEqual(shake(np.sin(2*np.pi*t),0*t,v)[-1],"검토")
    self.assertEqual(shake(t,0*t,v)[-1],"기준 미만")
    self.assertIsNone(shake(t,t,v))
