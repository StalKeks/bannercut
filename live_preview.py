import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog
import customtkinter as ctk
from ui import Button, NumberSlider, FONT
from PIL import Image
import bot
import captions


class LivePreview:
    def __init__(self, parent, app, collect, compact=False):
        self.compact=compact
        self.app, self.collect = app, collect
        self.queue = queue.Queue()
        self.version = 0
        self.pending = None
        self.busy = False
        self.source = next((p for folder in ('input','long_input') for p in (bot.ROOT/folder).glob('*') if p.suffix.lower() in bot.VIDEO), None)
        self.frame = ctk.CTkFrame(parent, fg_color='#12151b', corner_radius=14)
        self.frame.pack(fill='both', expand=True, padx=12 if compact else 20, pady=12 if compact else 20)
        top=ctk.CTkFrame(self.frame,fg_color='transparent');top.pack(fill='x',padx=12,pady=(10,6))
        ctk.CTkLabel(top,text='Предпросмотр' if compact else 'Живой предпросмотр',font=(FONT,15 if compact else 20,'bold')).pack(side='left')
        Button(top,text='Выбрать видео',width=112,height=30,font=(FONT,10),command=self.choose).pack(side='right')
        self.ad = ctk.BooleanVar(value=compact)
        self.selector=ctk.CTkSegmentedButton(self.frame, values=['Видео','С баннером'] if compact else ['Субтитры','Рекламная пауза'], command=lambda value:self.change_stage(value),height=28,font=(FONT,10))
        self.selector.pack(fill='x',padx=12,pady=6)
        self.selector.set('С баннером' if compact else 'Субтитры')
        self.image = ctk.CTkLabel(self.frame,text='Добавь видео — здесь появится реальный кадр',width=180 if compact else 400,height=160 if compact else 400,wraplength=250)
        self.image.pack(fill='both',expand=True,padx=8,pady=6)
        self.image.bind('<Configure>',lambda event:self.fit_image())
        self.status = ctk.CTkLabel(self.frame,text='',text_color='#8e95a4',wraplength=260 if compact else 380,font=(FONT,10))
        self.status.pack(padx=10,pady=(0,10))
        self.frame.after(100,self.poll)
        self.request()

    def choose(self):
        path=filedialog.askopenfilename(parent=self.frame,title='Видео для настройки',filetypes=[('Видео','*.mp4 *.mov *.mkv *.webm')])
        if path:self.source=Path(path);self.request()

    def change_stage(self,value):
        self.ad.set(value in ('Рекламная пауза','С баннером'));self.request()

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
                    notice=''
                    if ad and len(banners)!=1:notice='Добавь один баннер, чтобы увидеть его в кадре'
                    duration=bot.info(source)[0]
                    moment=duration*float(options.get('banner_time',50))/100
                    args=[f,'-v','error','-ss',str(min(moment,max(0,duration-.05))),*bot.segments.input_args(source)]
                    filters,canvas=bot.canvas_filters(options)
                    if ad and len(banners)==1:
                        args+=['-i',str(banners[0])]
                        filters+=[f'[1:v][{canvas}]scale2ref=w=iw*{float(options.get("banner_size",60))/100}:h=ow/mdar[small][bg]']
                        y={'top':'H*0.08','bottom':'H-h-H*0.08'}.get(options.get('banner_position'),'(H-h)/2')
                        filters+=[f'[bg][small]overlay=(W-w)/2:{y}[styled]']
                    else:
                        words=[(0,1,'ТВОИ'),(1,2,'НОВЫЕ'),(2,3,'СУБТИТРЫ')]
                        if self.compact:
                            transcript=captions.transcript_path(source)
                            words=[]
                            if transcript.exists():
                                import json
                                all_words=json.loads(transcript.read_text(encoding='utf-8'))['words']
                                active=next((index for index,(a,b,word) in enumerate(all_words) if a<=moment<b),None)
                                if active is not None:
                                    first=(active//3)*3
                                    words=[(a-moment,b-moment,word) for a,b,word in all_words[first:first+3]]
                        if not options.get('subtitles_enabled',True):words=[];notice='Реальный кадр · субтитры выключены'
                        if words:
                            captions.write_ass(words,d/'text.ass',colors['text_color'],colors['outline_color'],options)
                            escaped=str(d/'text.ass').replace('\\','/').replace(':',r'\:').replace("'",r"\'")
                            filters+=[f"[{canvas}]setpts=PTS-STARTPTS,ass=filename='{escaped}'[styled]"]
                        else:
                            filters+=[f'[{canvas}]null[styled]']
                            if not notice:notice='Реальный кадр · в этой точке нет текста' if transcript.exists() else 'Реальный кадр · текст ещё не распознан'
                    filters+=['[styled]scale=420:470:force_original_aspect_ratio=decrease[frame]']
                    args+=['-filter_complex',';'.join(filters),'-map','[frame]','-frames:v','1','-an','-f','image2pipe','-vcodec','png','-']
                    result=subprocess.run(args,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if result.returncode:raise ValueError(result.stderr.decode('utf-8',errors='replace')[-400:])
                    image=Image.open(BytesIO(result.stdout)).convert('RGB');image.load()
                    self.queue.put((version,image,None,notice))
            except Exception as error:self.queue.put((version,None,str(error),''))
        threading.Thread(target=work,daemon=True).start()

    def fit_image(self):
        if not hasattr(self,'original_image'):return
        width=max(100,self.image.winfo_width()-12);height=max(100,self.image.winfo_height()-12)
        image=self.original_image.copy();image.thumbnail((width,height))
        if getattr(self,'last_size',None)==image.size:return
        self.last_size=image.size
        self.photo=ctk.CTkImage(image,size=image.size)
        self.image.configure(image=self.photo,text='')

    def poll(self):
        while not self.queue.empty():
            version,image,error,notice=self.queue.get();self.busy=False
            if version!=self.version:continue
            if error:self.status.configure(text=error);continue
            self.original_image=image
            self.last_size=None
            self.fit_image()
            self.status.configure(text=notice or ('Реальный кадр с баннером' if self.compact else 'Настройки применены к кадру'))
        self.frame.after(100,self.poll)
