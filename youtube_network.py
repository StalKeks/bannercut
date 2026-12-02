"""DNS fallback confined to yt-dlp's urllib transport; TLS still verifies the original host."""
import socket,json,urllib.request,threading,ssl
from contextlib import contextmanager
from urllib.parse import urlencode
_lock=threading.Lock()
@contextmanager
def reliable_youtube_dns():
 import yt_dlp.networking._urllib as transport
 original=transport.create_connection;factory=transport._create_http_connection;cache={};rotate={}
 def connect(address,*args,**kwargs):
  try:
   if address[0] in rotate:raise socket.gaierror('Retry with protected DNS')
   return original(address,*args,**kwargs)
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
   ips=cache[host];offset=rotate.get(host,0)%len(ips)
   for ip in ips[offset:]+ips[:offset]:
    try:return original((ip,port),*args,**kwargs)
    except OSError as exc:error=exc
   raise error
 def connection_factory(*args,**kwargs):
  conn=factory(*args,**kwargs);original_connect=conn.connect
  def connect_with_retry():
   host=conn.host
   allowed=host.endswith(('.youtube.com','.googlevideo.com','.ytimg.com')) or host in ('youtube.com','youtu.be')
   for attempt in range(3):
    try:return original_connect()
    except (TimeoutError,ssl.SSLError) as error:
     if not allowed or isinstance(error,ssl.SSLCertVerificationError) or 'timed out' not in str(error).lower() or attempt==2:raise
     conn.close();rotate[host]=rotate.get(host,-1)+1
  conn.connect=connect_with_retry
  return conn
 with _lock:
  transport.create_connection=connect
  transport._create_http_connection=connection_factory
  try:yield
  finally:
   transport.create_connection=original
   transport._create_http_connection=factory
