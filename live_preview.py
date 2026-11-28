import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog
import customtkinter as ctk
from ui import Button, NumberSlider
from PIL import Image
import bot
import captions


class LivePreview:
    def __init__(self, parent, app, collect):
        self.app, self.collect = app, collect
        self.queue = queue.Queue()
        self.version = 0
        self.pending = None
        self.busy = False
        self.source = next((p for folder in ('input','long_input') for p in (bot.ROOT/folder).glob('*') if p.suffix.lower() in bot.VIDEO), None)
        self.frame = ctk.CTkFrame(parent, fg_color='#10141e', corner_radius=18)
        self.frame.pack(side='right', fill='both', expand=True, padx=(10,20), pady=20)
        ctk.CTkLabel(self.frame,text='Живой предпросмотр',font=('Segoe UI',20,'bold')).pack(pady=(20,6))
        ctk.CTkLabel(self.frame,text='Тестовая надпись · реальные фильтры видео',text_color='#9299ad').pack()
        Button(self.frame,text='Выбрать видео',command=self.choose).pack(pady=12)
        self.ad = ctk.BooleanVar(value=False)
        ctk.CTkSegmentedButton(self.frame, values=['Субтитры','Рекламная пауза'], command=lambda value:self.change_stage(value)).pack(pady=6)
        self.image = ctk.CTkLabel(self.frame,text='Выберите видео для предпросмотра',width=400,height=400)
        self.image.pack(fill='both',expand=True,padx=12,pady=10)
        self.status = ctk.CTkLabel(self.frame,text='',text_color='#9299ad',wraplength=380)
        self.status.pack(pady=(0,15))
        self.frame.after(100,self.poll)
        self.request()

    def choose(self):
        path=filedialog.askopenfilename(parent=self.frame,title='Видео для настройки',filetypes=[('Видео','*.mp4 *.mov *.mkv *.webm')])
        if path:self.source=Path(path);self.request()

    def change_stage(self,value):
        self.ad.set(value=='Рекламная пауза');self.request()

    def request(self,*args):
        self.version += 1
        if self.pending:self.frame.after_cancel(self.pending)
        self.pending=self.frame.after(450,self.start)

    def start(self):
        self.pending=None
        if self.busy:
            self.pending=self.frame.after(250,self.start);return
        if not self.source:return
        try: options=self.collect()
        except ValueError:
            self.status.configure(text='Завершите ввод корректного значения');return
        self.busy=True
        version=self.version
        source=self.source
        colors=dict(self.app.colors)
        ad=self.ad.get()
        self.status.configure(text='Обновление кадра…')
        def work():
            try:
                with tempfile.TemporaryDirectory() as directory:
                    d=Path(directory);f=bot.imageio_ffmpeg.get_ffmpeg_exe()
                    def run(args):
                        r=subprocess.run([f,'-v','error','-y',*args],capture_output=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                        if r.returncode:raise ValueError(r.stderr[-400:])
                    # One-second samples keep live changes fast and never touch originals.
                    run(['-i',str(source),'-t','1','-an','-vf','scale=640:-2','-c:v','libx264','-preset','ultrafast',str(d/'video.mp4')])
                    banners=[p for p in (bot.ROOT/'banner').iterdir() if p.suffix.lower() in bot.VIDEO|bot.IMAGE]
                    if not banners:raise ValueError('Добавьте баннер в папку banner')
                    run([*(['-loop','1'] if banners[0].suffix.lower() in bot.IMAGE else []),'-i',str(banners[0]),'-t','1','-an','-vf','scale=640:-2','-c:v','libx264','-preset','ultrafast',str(d/'banner.mp4')])
                    captions.write_ass([(0,1,'ТВОИ'),(1,2,'НОВЫЕ'),(2,3,'СУБТИТРЫ')],d/'text.ass',colors['text_color'],colors['outline_color'],options)
                    args=bot.command(d/'video.mp4',d/'banner.mp4',d/'out.mp4',d/'text.ass',options)
                    r=subprocess.run(args,capture_output=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if r.returncode:raise ValueError(r.stderr[-400:])
                    t=float(options['banner_time'])/100
                    run(['-ss',str(t+0.3 if ad else max(.01,t/2)),'-i',str(d/'out.mp4'),'-frames:v','1',str(d/'frame.png')])
                    image=Image.open(d/'frame.png').convert('RGB');image.load()
                    self.queue.put((version,image,None))
            except Exception as error:self.queue.put((version,None,str(error)))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        while not self.queue.empty():
            version,image,error=self.queue.get();self.busy=False
            if version!=self.version:continue
            if error:self.status.configure(text=error);continue
            image.thumbnail((420,470))
            self.photo=ctk.CTkImage(image,size=image.size)
            self.image.configure(image=self.photo,text='')
            self.status.configure(text='Настройки применены к кадру · для проверки движения используйте предпросмотр видео')
        self.frame.after(100,self.poll)
