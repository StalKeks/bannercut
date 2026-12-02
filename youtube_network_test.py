import io,json,socket
from unittest.mock import patch
import yt_dlp.networking._urllib as transport
from youtube_network import reliable_youtube_dns
calls=[]
def connection(address,*args,**kwargs):
 calls.append(address)
 if address[0]=='www.youtube.com':raise socket.gaierror(11001,'blocked DNS')
 return 'connected'
class Resolver:
 def open(self,*args,**kwargs):return io.BytesIO(json.dumps({'Answer':[{'type':1,'data':'192.0.2.1'}]}).encode())
with patch.object(transport,'create_connection',connection),patch('urllib.request.build_opener',return_value=Resolver()) as resolver:
 with reliable_youtube_dns():
  for _ in range(2):assert transport.create_connection(('www.youtube.com',443))=='connected'
  assert resolver.return_value and calls[-1]==('192.0.2.1',443)
 assert transport.create_connection is connection
print('PASS fallback DNS, address caching and transport restoration')

from types import SimpleNamespace
attempts=[]
def factory(*args,**kwargs):
 def connect():
  attempts.append(1)
  if len(attempts)==1:raise TimeoutError('The handshake operation timed out')
  return 'TLS connected'
 return SimpleNamespace(host='rr1.googlevideo.com',connect=connect,close=lambda:None)
with patch.object(transport,'_create_http_connection',factory):
 with reliable_youtube_dns():assert transport._create_http_connection().connect()=='TLS connected'
 assert transport._create_http_connection is factory
assert len(attempts)==2
print('PASS retry on TLS handshake timeout and connection factory restoration')
