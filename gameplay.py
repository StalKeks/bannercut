"""Original procedural ball simulations. No downloaded footage or looping clips."""
import colorsys
import hashlib
import json
import math
import random
import subprocess
import threading
from pathlib import Path
from PIL import Image,ImageDraw,ImageChops,ImageFilter
import imageio_ffmpeg
from platform_utils import processing_lock

NAMES=['Разрушаемые кольца','Вращающиеся ворота','Спираль наружу','Спираль внутрь','Орбиты',
       'Четыре ротора','Двойной ротор','Ветряная мельница','Маятники','Турбина',
       'Пинбол','Пегборд','Соты','Бусины','Созвездие',
       'Лестница','Зигзаг','Лабиринт','Тоннели','Каскад',
       'Воронка','Песочные часы','Чаша','Двойная воронка','Волна',
       'Квадраты','Треугольники','Шестиугольники','Звезда','Двойная спираль']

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
        variant=state['deck'][-1];answer=[variant,int(key[:8],16)]
        if commit:
            state['deck'].pop();state['last']=variant;state['assignments'][key]=answer
        if commit or initialized:
            temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(state),encoding='utf-8');temporary.replace(path)
        return answer
    return state['assignments'][key]

class Simulation:
    def __init__(self,variant,seed):
        self.variant=variant;self.rng=random.Random(seed);self.phase=self.rng.random()*6.28
        self.x=160;self.y=160;self.vx=self.rng.choice([-1,1])*75;self.vy=10
        self.time=0;self.broken=set();self.trail=[];self.particles=[];self.round_time=0
        self.color=tuple(round(c*255) for c in colorsys.hsv_to_rgb((seed%1000)/1000,.65,1))

    def geometry(self):
        v=self.variant;t=self.time;items=[]
        def line(x,y,a,b,tag=None):items.append((x,y,a,b,tag))
        def arc(cx,cy,r,start,end,tag=None):
            count=max(6,int(abs(end-start)*r/9))
            for i in range(count):
                a=start+(end-start)*i/count;b=start+(end-start)*(i+1)/count
                line(cx+r*math.cos(a),cy+r*math.sin(a),cx+r*math.cos(b),cy+r*math.sin(b),tag)
        if v<5:
            for j in range(7):
                r=27+j*16
                if v==0 and j in self.broken:continue
                a=t*(.35+j*.07)*(1 if j%2 else -1)+self.phase
                if v in (2,3):
                    for k in range(20):
                        u=k/20*math.tau;rr=22+j*15+u*(2 if v==2 else -2)
                        line(160+rr*math.cos(u+a),160+rr*math.sin(u+a),160+(rr+.6)*math.cos(u+a+.31),160+(rr+.6)*math.sin(u+a+.31))
                else:arc(160+(12*math.sin(t+j) if v==4 else 0),160,r,a,a+math.tau-(.65 if v!=1 else 1.4),j if v==0 else None)
        elif v<10:
            centers={5:[(75,75),(245,75),(75,245),(245,245)],6:[(100,160),(220,160)],7:[(160,160)],8:[(80,65),(160,65),(240,65)],9:[(160,160)]}[v]
            for j,(cx,cy) in enumerate(centers):
                a=t*(1+j*.18)*(1 if j%2 else -1)+self.phase
                if v in (5,6):arc(cx,cy,48 if v==6 else 55,a,a+4.5)
                elif v==8:
                    ex=cx+65*math.sin(math.sin(t+j));ey=cy+110*math.cos(math.sin(t+j));line(cx,cy,ex,ey);arc(ex,ey,12,0,math.tau)
                else:
                    for k in range(4 if v==7 else 9):
                        b=a+math.tau*k/(4 if v==7 else 9);line(cx+22*math.cos(b),cy+22*math.sin(b),cx+125*math.cos(b+.35),cy+125*math.sin(b+.35))
        elif v<15:
            for row in range(5):
                for col in range(5):
                    if v!=13 and row==2 and col==2:continue
                    cx=48+col*55+(20 if row%2 and v==11 else 0);cy=65+row*45
                    r={10:12,11:6,12:15,13:9,14:5}[v]
                    if v==14:cx+=18*math.sin(t+row+col);cy+=10*math.cos(t*.7+col)
                    if v==13:cx=160+(row+1)*24*math.cos(col*1.25+t*.3);cy=160+(row+1)*24*math.sin(col*1.25+t*.3)
                    arc(cx,cy,r,0,math.tau)
        elif v<20:
            for j in range(7):
                y=55+j*33-(20 if v in (15,16) and j==3 else 0);offset=35*math.sin(t*.8+j) if v==18 else 0
                if v==15:line(35+j*30,y,95+j*30,y)
                elif v==16:line(20 if j%2 else 100,y,220 if j%2 else 300,y+15)
                elif v==17:
                    gap=160 if j==3 else 60 if j%2 else 230;line(20,y,gap-25,y);line(gap+25,y,300,y)
                elif v==18:line(20,y,115+offset,y);line(175+offset,y,300,y)
                else:line(35+(j%3)*80,y,95+(j%3)*80,y+20)
        elif v<25:
            if v==20:line(25,60,135,260);line(295,60,185,260)
            elif v==21:
                for a,b in [(20,140),(300,180)]:line(a,30,b,160);line(b,160,a,290)
            elif v==22:arc(160,135,125,0,math.pi)
            elif v==23:
                for j in range(2):
                    x=20+j*150;line(x,60,x+55,250);line(x+130,60,x+80,250)
            else:
                for j in range(32):
                    x=15+j*9;line(x,170+60*math.sin(x*.025+t),x+9,170+60*math.sin((x+9)*.025+t))
        else:
            sides={25:4,26:3,27:6,28:10,29:60}[v]
            for j in range(4 if v!=29 else 2):
                a=t*(.2+j*.1)+self.phase;r=45+j*25
                for k in range(sides-1):
                    b=a+math.tau*k/sides;c=a+math.tau*(k+1)/sides
                    r1=r*(.55 if v==28 and k%2 else 1);r2=r*(.55 if v==28 and (k+1)%2 else 1)
                    if v==29:r1=20+k*1.8;r2=r1+1.8;b+=j*math.pi;c+=j*math.pi
                    line(160+r1*math.cos(b),160+r1*math.sin(b),160+r2*math.cos(c),160+r2*math.sin(c))
        return items

    def step(self,dt=1/30):
        if self.variant==0 and len(self.broken)==7 and self.time-self.round_time>4:
            self.broken.clear();self.round_time=self.time
        for _ in range(3):
            h=dt/3;self.time+=h;self.vy+=100*h;self.x+=self.vx*h;self.y+=self.vy*h
            for x,y,a,b,tag in self.geometry():
                dx=a-x;dy=b-y;u=max(0,min(1,((self.x-x)*dx+(self.y-y)*dy)/max(.001,dx*dx+dy*dy)))
                px=x+u*dx;py=y+u*dy;nx=self.x-px;ny=self.y-py;distance=math.hypot(nx,ny)
                if .001<distance<8:
                    nx/=distance;ny/=distance;velocity=self.vx*nx+self.vy*ny
                    self.x=px+nx*8;self.y=py+ny*8
                    if velocity<0:self.vx-=1.94*velocity*nx;self.vy-=1.94*velocity*ny
                    if tag is not None:self.broken.add(tag)
                    for k in range(3):self.particles.append([px,py,self.rng.uniform(-70,70),self.rng.uniform(-70,70),.4])
            if self.x<16:self.x=16;self.vx=abs(self.vx)
            if self.x>304:self.x=304;self.vx=-abs(self.vx)
            if self.y<16:self.y=16;self.vy=abs(self.vy)
            if self.y>304:self.y=304;self.vy=-max(125,abs(self.vy)*.94)
            speed=math.hypot(self.vx,self.vy)
            if speed>240:self.vx*=240/speed;self.vy*=240/speed
        self.trail.append((self.x,self.y));self.trail=self.trail[-14:]
        for p in self.particles:p[0]+=p[2]*dt;p[1]+=p[3]*dt;p[4]-=dt
        self.particles=[p for p in self.particles if p[4]>0]

    def frame(self):
        image=Image.new('RGB',(360,320),'#04060a');d=ImageDraw.Draw(image)
        for x,y,a,b,tag in self.geometry():d.line((x+20,y,a+20,b),fill=self.color,width=3)
        for i,(x,y) in enumerate(self.trail):
            c=tuple(int(v*(i+1)/len(self.trail)*.55) for v in self.color);r=2+i/5;d.ellipse((x+20-r,y-r,x+20+r,y+r),fill=c)
        for x,y,vx,vy,life in self.particles:d.ellipse((x+19,y-1,x+21,y+1),fill=self.color)
        d.ellipse((self.x+14,self.y-6,self.x+26,self.y+6),fill='#ffffff')
        return ImageChops.add(image,image.filter(ImageFilter.GaussianBlur(3)))

def generate(path,duration,variant,seed,stop=None,progress=lambda value:None):
    sim=Simulation(variant,seed)
    args=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','360x320','-r','30','-i','-','-an','-c:v','libx264','-preset','ultrafast','-crf','22','-pix_fmt','yuv420p',str(path)]
    frames=max(1,math.ceil(duration*30))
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
            process.stdin.write(sim.frame().tobytes());sim.step()
            if i%30==0:progress(i/frames)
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
        self.playing=True;self.variant=0;self.seeds=[random.SystemRandom().randrange(2**31) for _ in NAMES]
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
        self.title.configure(text=f'{variant+1:02d} · '+NAMES[variant]);self.pause.configure(text='Ⅱ Пауза')
        for i,card in enumerate(self.cards):card.configure(border_color='#7396ff' if i==variant else '#303540',fg_color='#26334e' if i==variant else '#1b2029')
        self.draw()

    def restart(self):
        self.seeds[self.variant]=(self.seeds[self.variant]+1+random.SystemRandom().randrange(2**31-1))%(2**31);self.select(self.variant)

    def toggle(self):
        self.playing=not self.playing;self.last=self.clock()
        self.pause.configure(text='Ⅱ Пауза' if self.playing else '▶ Продолжить')

    def draw(self):
        if self.closed or not hasattr(self,'simulation'):return
        image=self.simulation.frame();width=max(100,self.view.winfo_width()-12);height=max(100,self.view.winfo_height()-12)
        scale=min(width/image.width,height/image.height)
        size=(max(1,round(image.width*scale)),max(1,round(image.height*scale)))
        self.photo=self.ctk.CTkImage(image,size=size);self.view.configure(image=self.photo)

    def tick(self):
        if self.closed:return
        now=self.clock()
        if self.playing:
            self.accumulator+=min(.15,now-self.last)
            moved=False
            while self.accumulator>=1/30:
                self.simulation.step();self.accumulator-=1/30;moved=True
            if moved:self.draw()
        self.last=now;self.timer=self.window.after(33,self.tick)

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
