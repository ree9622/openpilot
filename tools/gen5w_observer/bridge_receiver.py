"""Opt-in authenticated pairing response for the foreground app only."""
import hashlib
import hmac
import observe


def acknowledge(sock,peer,key,packet):
  try:
    sock.sendto(hmac.new(key,b"ack "+packet,hashlib.sha256).digest(),peer)
  except OSError:
    pass


if __name__=="__main__":
  raise SystemExit(observe.main(acknowledge))
