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
