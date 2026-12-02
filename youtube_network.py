"""DNS fallback confined to yt-dlp's urllib transport; TLS still verifies the original host."""
import socket,json,urllib.request,threading
from contextlib import contextmanager
from urllib.parse import urlencode
_lock=threading.Lock()
@contextmanager
def reliable_youtube_dns():
 import yt_dlp.networking._urllib as transport
 original=transport.create_connection;cache={}
 def connect(address,*args,**kwargs):
  try:return original(address,*args,**kwargs)
  except socket.gaierror:
   host,port=address
   if not (host.endswith(('.youtube.com','.googlevideo.com','.ytimg.com')) or host in ('youtube.com','youtu.be')):raise
   if host not in cache:
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));errors=[]
    for endpoint in ('https://dns.google/resolve','https://cloudflare-dns.com/dns-query'):
     try:
      request=urllib.request.Request(endpoint+'?'+urlencode({'name':host,'type':'A'}),headers={'Accept':'application/dns-json'})
      with opener.open(request,timeout=10) as response:data=json.load(response)
      ips=[r['data'] for r in data.get('Answer',[]) if r.get('type')==1]
      if ips:cache[host]=ips;break
     except OSError as error:errors.append(error)
    if host not in cache:raise OSError('Не удалось определить адрес YouTube через резервный DNS')
   error=None
   for ip in cache[host]:
    try:return original((ip,port),*args,**kwargs)
    except OSError as exc:error=exc
   raise error
 with _lock:
  transport.create_connection=connect
  try:yield
  finally:transport.create_connection=original
