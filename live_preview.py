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
        self.frame = ctk.CTkFrame(parent, fg_color='#111914', corner_radius=18)
        self.frame.pack(side='right', fill='both', expand=True, padx=(10,20), pady=20)
        ctk.CTkLabel(self.frame,text='Живой предпросмотр',font=('Segoe UI',20,'bold')).pack(pady=(20,6))
        ctk.CTkLabel(self.frame,text='Тестовая надпись · реальные фильтры видео',text_color='#8b9e8f').pack()
        Button(self.frame,text='Выбрать видео',command=self.choose).pack(pady=12)
        self.ad = ctk.BooleanVar(value=False)
        ctk.CTkSegmentedButton(self.frame, values=['Субтитры','Рекламная пауза'], command=lambda value:self.change_stage(value)).pack(pady=6)
        self.image = ctk.CTkLabel(self.frame,text='Выберите видео для предпросмотра',width=400,height=400)
        self.image.pack(fill='both',expand=True,padx=12,pady=10)
        self.status = ctk.CTkLabel(self.frame,text='',text_color='#8b9e8f',wraplength=380)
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
                    from io import BytesIO
                    banners=[p for p in (bot.ROOT/'banner').iterdir() if p.suffix.lower() in bot.VIDEO|bot.IMAGE]
                    if len(banners)!=1:raise ValueError('Нужен один баннер в папке banner')
                    duration=bot.info(source)[0]
                    moment=duration*float(options.get('banner_time',50))/100
                    args=[f,'-v','error','-ss',str(min(moment,max(0,duration-.05))),*bot.segments.input_args(source)]
                    filters,canvas=bot.canvas_filters(options)
                    if ad:
                        args+=['-i',str(banners[0])]
                        filters+=[f'[1:v][{canvas}]scale2ref=w=iw*{float(options.get("banner_size",60))/100}:h=ow/mdar[small][bg]']
                        y={'top':'H*0.08','bottom':'H-h-H*0.08'}.get(options.get('banner_position'),'(H-h)/2')
                        filters+=[f'[bg][small]overlay=(W-w)/2:{y}[styled]']
                    else:
                        captions.write_ass([(0,1,'ТВОИ'),(1,2,'НОВЫЕ'),(2,3,'СУБТИТРЫ')],d/'text.ass',colors['text_color'],colors['outline_color'],options)
                        escaped=str(d/'text.ass').replace('\\','/').replace(':',r'\:').replace("'",r"\'")
                        filters+=[f"[{canvas}]setpts=PTS-STARTPTS,ass=filename='{escaped}'[styled]"]
                    filters+=['[styled]scale=420:470:force_original_aspect_ratio=decrease[frame]']
                    args+=['-filter_complex',';'.join(filters),'-map','[frame]','-frames:v','1','-an','-f','image2pipe','-vcodec','png','-']
                    result=subprocess.run(args,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if result.returncode:raise ValueError(result.stderr.decode('utf-8',errors='replace')[-400:])
                    image=Image.open(BytesIO(result.stdout)).convert('RGB');image.load()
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
