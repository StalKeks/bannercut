"""Offline downloader integration: URL checks and automatic-processing event."""
import tempfile,queue
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import youtube_import as module
for value in ['https://youtu.be/abc','https://youtube.com/watch?v=abc']:module.validate_url(value)
for value in ['https://evil.com/watch?v=x','https://youtube.com/playlist?list=x']:
 try:module.validate_url(value)
 except ValueError:pass
 else:raise AssertionError(value)
class Downloader:
 def __init__(self,options):self.options=options
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def extract_info(self,url,download):
  Path(self.options['outtmpl']).parent.joinpath('test.mp4').write_bytes(b'video')
  return {'id':'test'}
with tempfile.TemporaryDirectory() as directory:
 root=Path(directory);(root/'long_input').mkdir()
 app=SimpleNamespace(mode_names={'all':'all'},mode=SimpleNamespace(get=lambda:'all'),messages=queue.Queue(),report_progress=lambda *args:None)
 with patch.object(module.bot,'ROOT',root),patch.object(module.bot,'info',return_value=(60,True)),patch('yt_dlp.YoutubeDL',Downloader):
  module.download(app,'https://youtu.be/test');app.tool_worker.join(timeout=5)
  assert not app.tool_worker.is_alive()
  assert app.messages.get()[0]=='import_started'
  event=app.messages.get();assert event[0]=='youtube_done' and event[2] is None,event
  assert (root/'long_input/test.mp4').exists()
print('PASS YouTube URL checks, staged download and automatic-processing event')
