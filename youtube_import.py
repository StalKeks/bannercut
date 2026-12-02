"""Download one public YouTube video into the current processing project."""
from urllib.parse import urlparse
from pathlib import Path
import tempfile
import threading
from tkinter import messagebox
import bot

def validate_url(value):
 value=value.strip();p=urlparse(value)
 if p.scheme not in ('https','http') or p.hostname not in ('youtube.com','www.youtube.com','m.youtube.com','youtu.be') or p.username or p.password:
  raise ValueError('Вставьте ссылку на видео YouTube.')
 if not (p.path=='/watch' and 'v=' in p.query or p.hostname=='youtu.be' and p.path.strip('/') or p.path.startswith(('/shorts/','/live/'))):
  raise ValueError('Нужна ссылка на одно видео, не канал или плейлист.')
 return value

def paste_link(entry):
 try:text=entry.clipboard_get()
 except Exception:return 'break'
 try:
  if entry.select_present():entry.delete('sel.first','sel.last')
 except Exception:pass
 entry.insert('insert',text);return 'break'

def link_shortcut(event,entry):
 # Windows virtual-key codes remain the same for Latin V and Cyrillic М.
 import sys
 if sys.platform=='win32' and event.state & 4 and event.keycode==86:
  return paste_link(entry)


def open_dialog(app):
 if app.is_busy():messagebox.showinfo('YouTube','Дождитесь окончания текущей задачи.');return
 import customtkinter as ctk
 from ui import Button,FONT
 window=ctk.CTkToplevel(app.root);window.title('YouTube · BannerCut');window.geometry('560x270');window.transient(app.root)
 ctk.CTkLabel(window,text='Из YouTube — в готовые ролики',font=(FONT,20,'bold')).pack(pady=(22,12))
 entry=ctk.CTkEntry(window,placeholder_text='https://www.youtube.com/watch?v=…',height=40);entry.pack(fill='x',padx=24)
 entry.bind('<KeyPress>',lambda event:link_shortcut(event,entry),add='+')
 Button(window,text='Вставить из буфера',command=lambda:paste_link(entry),height=32).pack(fill='x',padx=24,pady=(8,0))
 def begin():
  try:url=validate_url(entry.get())
  except ValueError as error:messagebox.showerror('YouTube',str(error));return
  if app.is_busy():return
  window.destroy();download(app,url)
 Button(window,text='Скачать и обработать',command=begin,height=40).pack(fill='x',padx=24,pady=20)
 entry.bind('<Return>',lambda event:begin());entry.focus_set()

def download(app,url):
 root=bot.ROOT;destination='input' if app.mode_names[app.mode.get()]=='banner' else 'long_input'
 cancel=threading.Event();app.tool_stop=cancel;app.messages.put(('import_started',))
 def work():
  error=None;target=None
  try:
   from yt_dlp import YoutubeDL
   from youtube_network import reliable_youtube_dns
   import shutil
   from platform_utils import processing_lock
   class Logger:
    def debug(self,text):
     if not text.startswith('[debug]'):app.messages.put('YouTube: '+text)
    def warning(self,text):app.messages.put('YouTube: '+text)
    def error(self,text):app.messages.put('YouTube: '+text)
   app.report_progress(0,'Подключение к YouTube…',0,1)
   with processing_lock(root),tempfile.TemporaryDirectory(dir=root) as directory:
    def progress(data):
     if cancel.is_set():raise ValueError('Загрузка отменена')
     total=data.get('total_bytes') or data.get('total_bytes_estimate') or 1
     app.report_progress(min(.99,data.get('downloaded_bytes',0)/total),'Загрузка YouTube',0,1)
    opts={'logger':Logger(),'extractor_retries':1,'noplaylist':True,'format':'bestvideo[height<=1080]+bestaudio/best[height<=1080]/best','outtmpl':str(Path(directory)/'%(id)s.%(ext)s'),'ffmpeg_location':bot.imageio_ffmpeg.get_ffmpeg_exe(),'merge_output_format':'mp4','progress_hooks':[progress],'quiet':True,'no_warnings':False,'socket_timeout':15,'retries':2,'fragment_retries':2}
    node=shutil.which('node')
    if not node and Path('D:/node/node.exe').is_file():node='D:/node/node.exe'
    if node:opts['js_runtimes']={'node':{'path':node}}
    opts['compat_opts']={'prefer-legacy-http-handler'}
    with reliable_youtube_dns(),YoutubeDL(opts) as ydl:
     info=ydl.extract_info(url,download=True)
    if cancel.is_set():raise ValueError('Загрузка отменена')
    files=[p for p in Path(directory).iterdir() if p.suffix.lower() in bot.VIDEO]
    if len(files)!=1:raise ValueError('Не удалось получить видеофайл.')
    bot.info(files[0],False)
    target=root/destination/(info['id']+files[0].suffix)
    if target.exists():raise ValueError('Это видео уже добавлено.')
    files[0].replace(target)
  except Exception as exc:
   error=str(exc)
   if '11001' in error or 'getaddrinfo' in error:
    error='Не удалось найти сервер YouTube (ошибка DNS). Проверьте подключение к интернету или VPN.'
   elif 'Sign in' in error or 'not a bot' in error:
    error='YouTube запросил подтверждение входа. Это видео сейчас не удалось скачать без авторизации.'
  app.messages.put(('youtube_done',str(target) if target else None,error,cancel.is_set()))
 app.tool_worker=threading.Thread(target=work,daemon=True);app.tool_worker.start()
