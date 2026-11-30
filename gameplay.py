"""Original procedural ball simulations. No downloaded footage or looping clips."""
from minigames import NAMES, RULES, Simulation
import hashlib
import json
import math
import random
import subprocess
import shutil
import threading
from pathlib import Path
from PIL import Image
import imageio_ffmpeg
from platform_utils import processing_lock, BASE_ROOT

_lock=threading.Lock()

def reserve(root,identity):
    with _lock,processing_lock(root,'.rotation.lock'):return _choice(root,identity,True)

def peek(root,identity):
    with _lock,processing_lock(root,'.rotation.lock'):return _choice(root,identity,False)

def _choice(root,identity,commit):
    path=Path(root)/'game_rotation.json'
    state=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'deck':[],'assignments':{}}
    if not isinstance(state,dict) or not isinstance(state.get('deck'),list) or not isinstance(state.get('assignments'),dict):raise ValueError('Повреждён файл чередования анимаций')
    if any(type(v) is not int or not 0<=v<30 for v in state['deck']) or len(set(state['deck']))!=len(state['deck']):raise ValueError('Повреждён порядок анимаций')
    for value in state['assignments'].values():
        if not isinstance(value,list) or len(value)!=2 or any(type(v) is not int for v in value) or not 0<=value[0]<30 or value[1]<0:raise ValueError('Повреждено назначение анимации')
    key=hashlib.sha256(identity.encode()).hexdigest()
    if key not in state['assignments']:
        initialized=False
        if not state['deck']:
            initialized=True
            state['deck']=list(range(30));random.SystemRandom().shuffle(state['deck'])
            if state.get('last')==state['deck'][-1]:state['deck'][0],state['deck'][-1]=state['deck'][-1],state['deck'][0]
        variant=state['deck'][-1];answer=[variant,1729+variant*7919]
        if commit:
            state['deck'].pop();state['last']=variant;state['assignments'][key]=answer
        if commit or initialized:
            temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(state),encoding='utf-8');temporary.replace(path)
        return answer
    variant=state['assignments'][key][0]
    return [variant,1729+variant*7919]


CACHE_VERSION='smooth-60fps-v4'
_cache_lock=threading.Lock()

def _digest(path):
    with path.open('rb') as file:return hashlib.file_digest(file,'sha256').hexdigest()

def generate(path,duration,variant,seed,stop=None,progress=lambda value:None):
    if not math.isfinite(duration) or duration<=0:raise ValueError('Некорректная длительность анимации')
    while not _cache_lock.acquire(timeout=.1):
        if stop is not None and stop.is_set():raise ValueError('Анимация отменена')
    try:
        root=BASE_ROOT/'game-cache'/CACHE_VERSION;root.mkdir(parents=True,exist_ok=True)
        master=root/f'{variant}-{seed}.mp4';metadata=master.with_suffix('.json')
        with processing_lock(root,f'{variant}-{seed}.lock'):
            valid=False
            try:
                data=json.loads(metadata.read_text(encoding='utf-8'))
                valid=(data['duration']>=duration and data['size']==master.stat().st_size and data['sha256']==_digest(master))
            except (OSError,ValueError,KeyError,TypeError):pass
            if not valid:
                temporary=master.with_name(master.stem+'.partial.mp4')
                length=math.ceil(duration/5)*5
                try:
                    _render(temporary,length,variant,seed,stop,progress)
                    temporary.replace(master)
                    data={'duration':length,'size':master.stat().st_size,'sha256':_digest(master)}
                    pending=metadata.with_suffix('.tmp');pending.write_text(json.dumps(data),encoding='utf-8');pending.replace(metadata)
                finally:temporary.unlink(missing_ok=True)
            if stop is not None and stop.is_set():raise ValueError('Анимация отменена')
            shutil.copyfile(master,path);progress(1.)
    finally:_cache_lock.release()


def _render(path,duration,variant,seed,stop=None,progress=lambda value:None):
    sim=Simulation(variant,seed)
    args=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','720x640','-r','60','-i','-','-an','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p',str(path)]
    frames=max(1,math.ceil(duration*60))
    process=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    done=threading.Event()
    def cancel():
        while not done.wait(.1):
            if stop is not None and stop.is_set():
                try:
                    process.terminate()
                    try:process.wait(timeout=3)
                    except subprocess.TimeoutExpired:process.kill()
                except OSError:pass
                return
    watcher=threading.Thread(target=cancel,daemon=True);watcher.start()
    try:
        for i in range(frames):
            if stop is not None and stop.is_set():raise ValueError('Анимация отменена')
            process.stdin.write(sim.frame(scale=2).tobytes());sim.step(1/60)
            if i%60==0:progress(i/frames)
        process.stdin.close();error=process.stderr.read();process.wait()
        if process.returncode:raise ValueError(error.decode('utf-8',errors='replace'))
    finally:
        done.set()
        if process.poll() is None:process.kill();process.wait()
        watcher.join(timeout=4)
        process.stderr.close()
        if not process.stdin.closed:
            try:process.stdin.close()
            except BrokenPipeError:pass


class GameCatalog:
    def __init__(self,app):
        import time
        import customtkinter as ctk
        from ui import Button,FONT
        self.ctk=ctk;self.clock=time.monotonic;self.closed=False;self.timer=None
        self.playing=True;self.variant=0;self.seeds=[1729+i*7919 for i in range(30)]
        self.last=self.clock();self.accumulator=0
        self.window=ctk.CTkToplevel(app.root);self.window.title('Анимации · BannerCut');self.window.geometry('1100x780');self.window.minsize(880,620);self.window.configure(fg_color='#0e1014');self.window.transient(app.root)
        self.window.grid_columnconfigure(1,weight=1);self.window.grid_rowconfigure(1,weight=1)
        ctk.CTkLabel(self.window,text='Выбери сцену — посмотри её в движении',font=(FONT,22,'bold'),anchor='w').grid(row=0,column=0,columnspan=2,sticky='ew',padx=24,pady=(20,16))
        listing=ctk.CTkScrollableFrame(self.window,width=370,fg_color='#14171d',corner_radius=16)
        listing.grid(row=1,column=0,sticky='ns',padx=(20,12),pady=(0,20))
        self.cards=[];self.thumbnails=[]
        for i,name in enumerate(NAMES):
            sim=Simulation(i,self.seeds[i])
            for _ in range(30):sim.step()
            picture=sim.frame();picture.thumbnail((150,134))
            photo=ctk.CTkImage(picture,size=picture.size);self.thumbnails.append(photo)
            title=f'{i+1:02d} · '+(name.replace(' ','\n',1) if len(name)>18 else name)
            card=Button(listing,text=title,image=photo,compound='top',width=170,height=188,font=(FONT,11),border_width=1,border_color='#303540',fg_color='#1b2029',command=lambda v=i:self.select(v))
            card.grid(row=i//2,column=i%2,padx=5,pady=5,sticky='nsew');self.cards.append(card)
        panel=ctk.CTkFrame(self.window,fg_color='#14171d',corner_radius=16);panel.grid(row=1,column=1,sticky='nsew',padx=(0,20),pady=(0,20))
        self.title=ctk.CTkLabel(panel,text='',font=(FONT,20,'bold'));self.title.pack(pady=(22,4))
        ctk.CTkLabel(panel,text='Живая симуляция · как при экспорте',text_color='#929caf',font=(FONT,11)).pack(pady=(0,8))
        self.rule=ctk.CTkLabel(panel,text='',wraplength=430,text_color='#c4cee0',font=(FONT,13));self.rule.pack(padx=18,pady=(0,6))
        self.view=ctk.CTkLabel(panel,text='',fg_color='#04060a',width=400,height=320);self.view.pack(fill='both',expand=True,padx=18,pady=12)
        self.view.bind('<Configure>',lambda event:self.draw())
        controls=ctk.CTkFrame(panel,fg_color='transparent');controls.pack(fill='x',padx=18,pady=(6,12))
        Button(controls,text='←',width=34,command=lambda:self.select((self.variant-1)%30)).pack(side='left',padx=(0,8))
        self.pause=Button(controls,text='Ⅱ Пауза',width=110,command=self.toggle);self.pause.pack(side='left',padx=(0,8))
        Button(controls,text='Новый прогон',width=104,command=self.restart).pack(side='left',fill='x',expand=True,padx=(0,8))
        Button(controls,text='→',width=34,command=lambda:self.select((self.variant+1)%30)).pack(side='left')
        ctk.CTkLabel(panel,text='Просмотр не меняет порядок анимаций в твоих роликах.',wraplength=420,text_color='#929caf',font=(FONT,11)).pack(padx=18,pady=(0,20))
        self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.window.bind('<Destroy>',lambda event:self.close() if event.widget==self.window else None,add='+')
        self.select(0);self.tick();self.window.lift()

    def select(self,variant):
        self.variant=variant;self.simulation=Simulation(variant,self.seeds[variant]);self.playing=True
        self.last=self.clock();self.accumulator=0
        self.rule.configure(text=RULES[variant]);self.title.configure(text=f'{variant+1:02d} · '+NAMES[variant]);self.pause.configure(text='Ⅱ Пауза')
        for i,card in enumerate(self.cards):card.configure(border_color='#7396ff' if i==variant else '#303540',fg_color='#26334e' if i==variant else '#1b2029')
        self.draw()

    def restart(self):
        self.seeds[self.variant]=(self.seeds[self.variant]+1+random.SystemRandom().randrange(2**31-1))%(2**31);self.select(self.variant)

    def toggle(self):
        self.playing=not self.playing;self.last=self.clock()
        self.pause.configure(text='Ⅱ Пауза' if self.playing else '▶ Продолжить')

    def draw(self):
        if self.closed or not hasattr(self,'simulation'):return
        image=self.simulation.frame(scale=2);width=max(100,self.view.winfo_width()-12);height=max(100,self.view.winfo_height()-12)
        scale=min(width/image.width,height/image.height)
        size=(max(1,round(image.width*scale)),max(1,round(image.height*scale)))
        self.photo=self.ctk.CTkImage(image,size=size);self.view.configure(image=self.photo)

    def tick(self):
        if self.closed:return
        now=self.clock()
        if self.playing:
            self.accumulator+=min(.15,now-self.last)
            moved=False
            while self.accumulator>=1/60:
                self.simulation.step(1/60);self.accumulator-=1/60;moved=True
            if moved:self.draw()
        self.last=now;self.timer=self.window.after(16,self.tick)

    def close(self):
        if self.closed:return
        self.closed=True
        from tkinter import TclError
        if self.timer is not None:
            try:self.window.after_cancel(self.timer)
            except TclError:pass
        if self.window.winfo_exists():self.window.destroy()


def catalog(app):
    existing=getattr(app,'game_catalog',None)
    if existing is not None and not existing.closed and existing.window.winfo_exists():
        existing.window.deiconify();existing.window.lift();return existing
    app.game_catalog=GameCatalog(app)
    return app.game_catalog
