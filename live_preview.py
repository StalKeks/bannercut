import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog,TclError
import customtkinter as ctk
from ui import Button, FONT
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
        Button(self.frame,text='▶ Плеер и выбор отрезка',height=30,command=self.open_player).pack(fill='x',padx=12,pady=4)
        self.image = ctk.CTkLabel(self.frame,text='Добавь видео — здесь появится реальный кадр',width=180 if compact else 400,height=160 if compact else 400,wraplength=250)
        self.image.pack(fill='both',expand=True,padx=8,pady=6)
        self.image.bind('<Configure>',lambda event:self.fit_image())
        self.image.bind('<Button-1>',self.drag_start)
        self.image.bind('<B1-Motion>',self.drag_move)
        self.image.bind('<ButtonRelease-1>',self.drag_end)
        self.banner_aspect=3.0
        self.drag=None
        self.has_banner=False
        self.on_banner_change=None
        self.status = ctk.CTkLabel(self.frame,text='',text_color='#8e95a4',wraplength=260 if compact else 380,font=(FONT,10))
        self.status.pack(padx=10,pady=(0,10))
        self.closed=False
        self.poll_job=self.frame.after(100,self.poll)
        self.frame.bind('<Destroy>',lambda event:self.close(),add='+')
        self.request()

    def choose(self):
        path=filedialog.askopenfilename(parent=self.frame,title='Видео для настройки',filetypes=[('Видео','*.mp4 *.mov *.mkv *.webm')])
        if path:self.source=Path(path);self.request()

    def open_player(self):
        from player import open_player
        open_player(self.app,self.source)

    def change_stage(self,value):
        self.ad.set(value in ('Рекламная пауза','С баннером'));self.request()

    def request(self,*args):
        if self.closed:return
        self.version += 1
        if self.pending:self.frame.after_cancel(self.pending)
        self.pending=self.frame.after(450,self.start)

    def start(self):
        if self.closed:return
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
        def work(options=options):
            try:
                with tempfile.TemporaryDirectory() as directory:
                    d=Path(directory);f=bot.imageio_ffmpeg.get_ffmpeg_exe()
                    from io import BytesIO
                    banners=[p for p in (bot.ROOT/'banner').iterdir() if p.is_file() and p.suffix.lower() in bot.VIDEO|bot.IMAGE]
                    self.has_banner=len(banners)==1
                    notice=''
                    if ad and len(banners)!=1:notice='Добавь один баннер, чтобы увидеть его в кадре'
                    duration=bot.info(source)[0]
                    moment=duration*float(options.get('banner_time',50))/100
                    args=[f,'-v','error',*bot.segments.input_args(source,offset=min(moment,max(0,duration-.05)))]
                    has_ad=ad and len(banners)==1
                    if has_ad:args+=['-i',str(banners[0])]
                    if options.get('gameplay'):
                        import gameplay
                        variant,seed=gameplay.peek(bot.ROOT,repr((source.name,(source.stat().st_size,source.stat().st_mtime_ns))))
                        simulation=gameplay.Simulation(variant,seed)
                        for _ in range(45):simulation.step()
                        simulation.frame().save(d/'game.png');args+=['-i',str(d/'game.png')]
                        options=dict(options);options['_game_input']=2 if has_ad else 1
                    filters,canvas=bot.canvas_filters(options)
                    if ad and len(banners)==1:
                        filters+=[f'[1:v][{canvas}]scale2ref=w=iw*{float(options.get("banner_size",60))/100}:h=ow/mdar[small][bg]']
                        x=f'(W-w)*{float(options["banner_x"])}' if 'banner_x' in options else '(W-w)/2'
                        y={'top':'H*0.08','bottom':'H-h-H*0.08'}.get(options.get('banner_position'),'(H-h)/2')
                        if 'banner_y' in options:y=f'(H-h)*{float(options["banner_y"])}'
                        filters+=[f'[bg][small]overlay={x}:{y}[styled]']
                        try:
                            if banners[0].suffix.lower() in bot.IMAGE:
                                with Image.open(banners[0]) as banner_image:self.banner_aspect=banner_image.width/banner_image.height
                            else:
                                reader=bot.imageio_ffmpeg.read_frames(str(banners[0]));metadata=next(reader);reader.close();self.banner_aspect=metadata['size'][0]/metadata['size'][1]
                        except (OSError,ValueError):pass
                    else:
                        words=[(0,1,'ТВОИ'),(1,2,'НОВЫЕ'),(2,3,'СУБТИТРЫ')]
                        if self.compact:
                            transcript=captions.transcript_path(source)
                            words=[]
                            if transcript.exists():
                                all_words=captions.load_transcript(transcript)['words']
                                active=next((index for index,(a,b,word) in enumerate(all_words) if a<=moment<b),None)
                                if active is not None:
                                    first=(active//3)*3
                                    words=[(a-moment,b-moment,word) for a,b,word in all_words[first:first+3]]
                        if not options.get('subtitles_enabled',True):words=[];notice='Реальный кадр · субтитры выключены'
                        if words:
                            captions.write_ass(words,d/'text.ass',colors['text_color'],colors['outline_color'],options)
                            escaped=captions.filter_path(d/'text.ass')
                            filters+=[f"[{canvas}]setpts=PTS-STARTPTS,ass=filename='{escaped}'[styled]"]
                        else:
                            filters+=[f'[{canvas}]null[styled]']
                            if not notice:notice='Реальный кадр · в этой точке нет текста' if transcript.exists() else 'Реальный кадр · текст ещё не распознан'
                    filters+=['[styled]scale=420:470:force_original_aspect_ratio=decrease[frame]']
                    args+=['-filter_complex',';'.join(filters),'-map','[frame]','-frames:v','1','-an','-f','image2pipe','-vcodec','png','-']
                    result=subprocess.run(args,capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if result.returncode:raise ValueError(result.stderr.decode('utf-8',errors='replace')[-400:])
                    image=Image.open(BytesIO(result.stdout)).convert('RGB');image.load()
                    self.queue.put((version,image,None,notice))
            except Exception as error:self.queue.put((version,None,str(error),''))
        threading.Thread(target=work,daemon=True).start()

    def banner_box(self):
        if not hasattr(self,'photo'):return None
        width,height=self.photo.cget('size');left=(self.image.winfo_width()-width)/2;top=(self.image.winfo_height()-height)/2
        options=self.collect();bw=width*float(options.get('banner_size',60))/100;bh=bw/self.banner_aspect
        x=left+(width-bw)*float(options.get('banner_x',.5))
        y=top+(height-bh)*float(options.get('banner_y',.5))
        if 'banner_y' not in options:
            y={'top':top+height*.08,'bottom':top+height-bh-height*.08}.get(options.get('banner_position'),y)
        return x,y,bw,bh,left,top,width,height

    def drag_start(self,event):
        if not self.ad.get() or not self.has_banner or self.app.is_busy():return
        try:box=self.banner_box()
        except ValueError:return
        if box is None:return
        x,y,w,h,*_=box
        if x-8<=event.x<=x+w+12 and y-8<=event.y<=y+h+12:
            self.drag=('resize' if abs(event.x-x-w)<16 and abs(event.y-y-h)<16 else 'move',event.x,event.y,dict(self.collect()),box)

    def drag_move(self,event):
        if self.drag is None:return
        mode,sx,sy,original,box=self.drag
        x,y,w,h,left,top,width,height=box
        options=dict(original)
        if mode=='resize':
            percent=max(10,min(100,(w+event.x-sx)/width*100));options['banner_size']=round(percent)
        else:
            options['banner_x']=max(0,min(1,(x+event.x-sx-left)/max(1,width-w)))
            options['banner_y']=max(0,min(1,(y+event.y-sy-top)/max(1,height-h)))
        options['banner_position']='custom'
        if self.on_banner_change:self.on_banner_change(options)
        else:self.app.options.update(options)
        self.request()
        self.last_size=None;self.fit_image()

    def drag_end(self,event):
        if self.drag is None:return
        self.drag_move(event);self.drag=None
        if self.on_banner_change is None:
            try:self.app.save_settings()
            except ValueError:pass
        self.request()

    def fit_image(self):
        if not hasattr(self,'original_image'):return
        width=max(100,self.image.winfo_width()-12);height=max(100,self.image.winfo_height()-12)
        image=self.original_image.copy();image.thumbnail((width,height))
        if self.ad.get() and self.has_banner:
            try:options=self.collect()
            except ValueError:return
            from PIL import ImageDraw
            bw=image.width*float(options.get('banner_size',60))/100;bh=bw/self.banner_aspect
            x=(image.width-bw)*float(options.get('banner_x',.5));y=(image.height-bh)*float(options.get('banner_y',.5))
            if 'banner_y' not in options:y={'top':image.height*.08,'bottom':image.height-bh-image.height*.08}.get(options.get('banner_position'),y)
            draw=ImageDraw.Draw(image);draw.rectangle((x,y,x+bw,y+bh),outline='#91aaff',width=1);draw.rectangle((x+bw-5,y+bh-5,x+bw+4,y+bh+4),fill='white')
        if getattr(self,'last_size',None)==image.size:return
        self.last_size=image.size
        self.photo=ctk.CTkImage(image,size=image.size)
        self.image.configure(image=self.photo,text='')

    def poll(self):
        if self.closed:return
        while not self.queue.empty():
            version,image,error,notice=self.queue.get();self.busy=False
            if version!=self.version:continue
            if error:self.status.configure(text=error);continue
            self.original_image=image
            self.last_size=None
            self.fit_image()
            self.status.configure(text=notice or ('Перетащи баннер · размер — за белый угол' if self.compact else 'Настройки применены к кадру'))
        self.poll_job=self.frame.after(100,self.poll)

    def close(self):
        self.closed=True
        for job in (self.pending,self.poll_job):
            if job:
                try:self.frame.after_cancel(job)
                except TclError:pass
