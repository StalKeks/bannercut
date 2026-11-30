"""Event-driven, deterministic mini-games: escape, replication and changing arenas."""
import colorsys
import math
import random
from dataclasses import dataclass,field
from PIL import Image,ImageDraw,ImageFilter,ImageChops,ImageFont

TAU=math.tau
NAMES=['Побег из колец','Спиральный побег','Встречные кольца','Кольца с дверями','Сжимающиеся кольца',
 'Двойной пресс','Крестовой пресс','Гидравлические челюсти','Ротор-делитель','Двойные лезвия',
 'Побег рождает двоих','Побег рождает троих','Растущий шар','Ускорение от ударов','Растущий выход',
 'Замёрзшие попытки','Следы поражений','Паутина отскоков','Новые ворота','Живой лабиринт',
 'Разрушитель кирпичей','Бронированное кольцо','Цепное разрушение','Цветовой замок','Ключи от выхода',
 'Портальный побег','Поворот гравитации','Удар рождает двоих','Гонка к выходу','Ворота-множители']
RULES=[
 'Пройди через щель: кольцо рассыпается, снаружи появляется новое.',
 'Щели идут спиралью. Каждый выход открывает следующий слой.',
 'Соседние кольца вращаются навстречу. Пройденные заменяются новыми.',
 'Вращающиеся двери периодически сужают проход. Выход создаёт новый слой.',
 'Кольца сжимаются: успей найти щель, пока пространство уменьшается.',
 'Две палки сжимают шарик: при защемлении он разделяется на два.',
 'Пресс меняет ось. Каждое защемление создаёт два шарика.',
 'Две горизонтальные челюсти дробят попавшие между ними шарики.',
 'Удар вращающейся лопасти делит шарик надвое.',
 'Два лезвия: два разных касания подряд разделяют шарик.',
 'Каждый выбравшийся шарик создаёт два новых в центре.',
 'Каждый выбравшийся шарик создаёт три новых в центре.',
 'Каждый удар увеличивает шар. Заполни кольцо и разорви его.',
 'Каждый удар ускоряет шар. Выход открывает следующий раунд.',
 'Каждый удар расширяет щель, пока шарик не выберется.',
 'Не успевший выбраться шарик замирает и мешает следующему.',
 'Коснувшийся стены шарик становится препятствием. Новый стартует в центре.',
 'Отскоки от стены натягивают нити. Найди выход из растущей паутины.',
 'Каждый удар добавляет новые вращающиеся ворота.',
 'Двери лабиринта открываются по очереди. Найди выход наружу.',
 'Разбей кирпичи: очистка открывает выход и создаёт новый уровень.',
 'Каждая плитка выдерживает два удара. Пробей отверстие и выберись.',
 'Разбитая плитка разрушает соседние. Цепная реакция открывает выход.',
 'Каждый удар меняет цвет. Пройти можно только через сектор своего цвета.',
 'Собери три ключа: только тогда откроется выход из кольца.',
 'Порталы переносят шарик и меняют направление его полёта.',
 'После трёх ударов гравитация поворачивается. Найди вращающуюся щель.',
 'Каждый отскок от стены делит шарик на два. Заполни арену.',
 'Три цвета стартуют из центра. Побеждает первый выбравшийся.',
 'Проход через ворота x2 или x3 создаёт соответствующее число шариков.']

@dataclass
class Ball:
 x:float=160.;y:float=160.;vx:float=100.;vy:float=-25.;r:float=6.
 born:float=0.;cooldown:float=0.;last_hit:float=-10.;team:int=0;alive:bool=True
 passed_ring:int=-1;last_blade:int=-1;blade_time:float=-10.
 trail:list=field(default_factory=list)

@dataclass
class Ring:
 uid:int;r:float;angle:float;gap:float;omega:float;thickness:float=3.

class _Painter:
 def __init__(self,image,scale):self.image=image;self.draw=ImageDraw.Draw(image);self.scale=scale
 def text(self,coords,text,font,fill):
  if self.scale==1:return self.draw.text(coords,text,font=font,fill=fill)
  box=font.getbbox(text);mask=Image.new('L',(max(1,box[2]-box[0]),max(1,box[3]-box[1])))
  ImageDraw.Draw(mask).text((-box[0],-box[1]),text,font=font,fill=255)
  mask=mask.resize((mask.width*self.scale,mask.height*self.scale),Image.Resampling.LANCZOS)
  self.image.paste(fill,(round((coords[0]+box[0])*self.scale),round((coords[1]+box[1])*self.scale)),mask)
 def __getattr__(self,name):
  def draw(coords,*args,**kwargs):
   for key in ('width','radius'):
    if key in kwargs:kwargs[key]=max(1,round(kwargs[key]*self.scale))
   return getattr(self.draw,name)(tuple(n*self.scale for n in coords),*args,**kwargs)
  return draw

class Simulation:
 MAX_BALLS=96
 def __init__(self,variant,seed):
  if not 0<=variant<30:raise ValueError('Unknown scene')
  self.variant=variant;self.seed=seed;self.rng=random.Random(seed)
  self.time=0.;self.epoch=0.;self.level=1;self.finished_until=0.;self.uid=0
  self.stats={'escapes':0,'splits':0,'collisions':0,'spawned':0,'obstacles':0,'rounds':0,'keys':0,'broken':0}
  self.events=[];self.particles=[];self.balls=[];self.rings=[]
  self.font=ImageFont.load_default_imagefont()
  self._reset()
 @property
 def x(self):return self.balls[0].x if self.balls else 160.
 @property
 def y(self):return self.balls[0].y if self.balls else 160.
 @property
 def vx(self):return self.balls[0].vx if self.balls else 0.
 @property
 def vy(self):return self.balls[0].vy if self.balls else 0.
 def _event(self,name):
  self.events.append((self.time,name));self.events=self.events[-120:]
 def _color(self,index=0):
  return tuple(round(c*255) for c in colorsys.hsv_to_rgb(((self.seed%997)/997+self.variant*.073+index*.173+self.level*.035)%1,.68,1))
 def _spawn(self,x=160.,y=160.,r=6.,angle=None,team=0):
  if sum(b.alive for b in self.balls)>=self.MAX_BALLS:return None
  a=self.rng.uniform(-math.pi,math.pi) if angle is None else angle
  ball=Ball(x,y,120*math.cos(a),120*math.sin(a),r,self.time,self.time+.22,team=team)
  self.balls.append(ball);self.stats['spawned']+=1
  return ball
 def _reset(self):
  self.epoch=self.time;self.phase=self.rng.random()*TAU;self.balls=[];self.rings=[];self.fixed=[];self.strings=[];self.gates=[];self.coins=[];self.last_wall=None
  self.gravity_angle=math.pi/2;self.contacts=0;self.fails=0;self.finished_until=0.
  self._spawn(angle=self.phase)
  v=self.variant
  if v<5 or v==29:
   for j in range(4):self._new_ring(42+j*25,j)
  elif v in (21,22):
   self._new_ring(116,0,gap=0)
  else:self._new_ring(128,0,gap=0 if v in (5,6,7,8,9,12,20,27) else .85)
  if v==20:self.balls[0].vx=65;self.balls[0].vy=-155
  if v==14:self.rings[0].gap=.15
  if v==23:self.rings[0].gap=0
  self.tiles=[2 if v==21 else 1 for _ in range(18+(self.level%3)*2)]
  self.bricks=[{'x':48+col*32,'y':50+row*22,'hp':1+(self.level>2 and row==0)} for row in range(3) for col in range(7)]
  if v==24:
   for j in range(3):
    a=self.phase+j*TAU/3;self.coins.append([160+82*math.cos(a),160+82*math.sin(a)])
   self.rings[0].gap=0;self.stats['keys']=0
  if v==28:
   self.balls=[]
   for j in range(3):self._spawn(angle=self.phase+j*TAU/3,team=j)
  self.portals=[(160+76*math.cos(self.phase+j*math.pi),160+76*math.sin(self.phase+j*math.pi)) for j in range(2)]
 def _new_ring(self,r,j,gap=None):
  v=self.variant;self.uid+=1
  a=self.phase+(j*.7 if v in (1,29) else self.rng.uniform(-1,1))
  w=.8 if gap is None else gap
  omega=(.6+j*.08)*(-1 if v==2 and j%2 else 1)
  self.rings.append(Ring(self.uid,r,a,w,omega));self.stats['obstacles']+=1
 def _burst(self,x,y,color,count=12):
  for _ in range(count):
   a=self.rng.random()*TAU;s=self.rng.uniform(25,110)
   self.particles.append([x,y,math.cos(a)*s,math.sin(a)*s,.65,color])
  self.particles=self.particles[-450:]
 def _finish(self):
  if self.finished_until:return
  self.finished_until=self.time+1.;self.stats['rounds']+=1;self._event('round_completed')
  self._burst(160,160,self._color(),45)
  for b in self.balls:
   a=math.atan2(b.y-160,b.x-160);b.vx=150*math.cos(a);b.vy=150*math.sin(a)
 def _split(self,b,count=2):
  if not b.alive or self.time<b.cooldown:return False
  room=self.MAX_BALLS-sum(ball.alive for ball in self.balls)+1
  if room<2:
   self._finish();return False
  count=min(count,room);b.alive=False;self.stats['splits']+=1;self._event('split')
  a=math.atan2(b.vy,b.vx);r=max(3.2,b.r*.78)
  for j in range(count):
   angle=a+(j-(count-1)/2)*.9
   child=self._spawn(b.x+math.sin(angle)*r,b.y-math.cos(angle)*r,r,angle,b.team)
   if child:child.cooldown=self.time+.4
  self._burst(b.x,b.y,self._color(),6)
  if len(self.balls)>=self.MAX_BALLS-1:self._finish()
  return True
 def _escape(self,b,ring):
  if not b.alive:return
  b.passed_ring=-1
  self.stats['escapes']+=1;self._event('escape');self._burst(b.x,b.y,self._color(),16)
  v=self.variant
  if v<5 or v==29:
   if ring not in self.rings:return
   self.rings.remove(ring);self.stats['broken']+=1
   last=max((r.r for r in self.rings),default=90)
   self._new_ring(last+25,len(self.rings))
   if v==29:self._split(b,2+self.stats['escapes']%2)
   if self.stats['escapes']%4==0:self.level+=1
  elif v in (10,11):
   b.alive=False
   for _ in range(2 if v==10 else 3):self._spawn(team=self.stats['escapes']%3)
   if len(self.balls)>=self.MAX_BALLS-1:self._finish()
  else:self._finish()
 def _reflect(self,b,nx,ny,wall_vx=0,wall_vy=0):
  vn=(b.vx-wall_vx)*nx+(b.vy-wall_vy)*ny
  if vn<0:b.vx-=2*vn*nx;b.vy-=2*vn*ny
 def _wall_event(self,b,nx,ny):
  if self.time-b.last_hit<.07:return
  b.last_hit=self.time;self.stats['collisions']+=1;self.contacts+=1;self._event('bounce')
  v=self.variant
  if v==12:
   b.r=min(110,b.r+2.5);self._event('grow')
   if b.r>=105:self._finish()
  elif v==13:b.vx*=1.055;b.vy*=1.055
  elif v==14:self.rings[0].gap=min(1.9,self.rings[0].gap+.065)
  elif v==16:
   b.alive=False;x=160+nx*112;y=160+ny*112
   self.fixed.append((x,y,8));self.fixed=self.fixed[-22:];self.stats['obstacles']+=1;self.fails+=1
   self.rings[0].gap=min(1.6,.85+self.fails*.035);self._spawn();self._event('new_obstacle')
  elif v==17:
   point=(160+nx*125,160+ny*125)
   if self.last_wall:
    self.strings.append((*self.last_wall,*point));self.strings=self.strings[-24:];self.stats['obstacles']+=1;self._event('new_obstacle')
   self.last_wall=point;self.rings[0].gap=min(1.5,.85+self.contacts*.015)
  elif v==18:
   a=math.atan2(ny,nx);self.gates.append((160+nx*88,160+ny*88,a));self.gates=self.gates[-10:]
   self.stats['obstacles']+=1;self._event('new_obstacle')
  elif v==23:b.team=(b.team+1)%3
  elif v==26 and self.contacts%3==0:self.gravity_angle+=math.pi/2;self._event('gravity_changed')
  elif v==27:self._split(b)
 def _ring_gap(self,ring):
  age=self.time-self.epoch
  width=ring.gap
  if self.variant==3:width=.45+.65*(.5+.5*math.sin(age*1.7+ring.uid))
  return ring.angle+ring.omega*age,width
 def _ring_collision(self,b,ring,oldx,oldy):
  dx=b.x-160;dy=b.y-160;d=math.hypot(dx,dy)
  if d<.001:return
  nx,ny=dx/d,dy/d;old=math.hypot(oldx-160,oldy-160);angle=math.atan2(dy,dx)
  center,width=self._ring_gap(ring);delta=(angle-center+math.pi)%TAU-math.pi
  margin=math.asin(min(.95,(b.r+ring.thickness/2)/max(1,ring.r)))
  gap=width>0 and abs(delta)<max(0,width/2-margin)
  sector=int((angle+TAU)%TAU/TAU*len(self.tiles))%len(self.tiles)
  if self.variant in (21,22):gap=self.tiles[sector]==0
  if self.variant==23:gap=int(((angle-center)%TAU)/TAU*3)==b.team
  if gap and old<=ring.r<d:b.passed_ring=ring.uid
  if b.passed_ring==ring.uid and d-b.r>ring.r+ring.thickness/2:
   b.passed_ring=-1;self._escape(b,ring);return
  if d+b.r<ring.r:b.passed_ring=-1
  if gap:
   if d-b.r>ring.r+ring.thickness/2 and old-b.r<=ring.r+ring.thickness/2+6:self._escape(b,ring)
   return
  inside=old<=ring.r or ((self.variant<5 or self.variant==29) and b.passed_ring!=ring.uid)
  if inside and d+b.r>=ring.r-ring.thickness/2:
   b.x=160+nx*max(1,ring.r-b.r-ring.thickness/2);b.y=160+ny*max(1,ring.r-b.r-ring.thickness/2)
   self._reflect(b,-nx,-ny);self._wall_event(b,nx,ny)
   if self.variant in (21,22) and self.time-b.blade_time>.08:
    self.tiles[sector]=max(0,self.tiles[sector]-1);b.blade_time=self.time
    if self.tiles[sector]==0:
     self.stats['broken']+=1;self._event('brick_broken');self._burst(b.x,b.y,self._color(sector),8)
     if self.variant==22:
      self.tiles[(sector-1)%len(self.tiles)]=0;self.tiles[(sector+1)%len(self.tiles)]=0
  elif old>ring.r and abs(d-ring.r)<b.r+ring.thickness/2:
   b.x=160+nx*(ring.r+b.r+ring.thickness/2);b.y=160+ny*(ring.r+b.r+ring.thickness/2);self._reflect(b,nx,ny)
  # Round end caps keep narrow openings from acting like nonphysical teleporters.
  if width and width<TAU:
   for a in (center-width/2,center+width/2):
    x=160+ring.r*math.cos(a);y=160+ring.r*math.sin(a)
    self._point(b,x,y,ring.thickness/2)
 def _point(self,b,x,y,r):
  dx=b.x-x;dy=b.y-y;d=math.hypot(dx,dy);limit=b.r+r
  if .0001<d<limit:
   nx,ny=dx/d,dy/d;b.x=x+nx*limit;b.y=y+ny*limit;self._reflect(b,nx,ny)
   return True
  return False
 def _line(self,b,x,y,a,c,omega=0,pivot=None):
  dx=a-x;dy=c-y;u=max(0,min(1,((b.x-x)*dx+(b.y-y)*dy)/max(.0001,dx*dx+dy*dy)))
  px=x+u*dx;py=y+u*dy;ex=b.x-px;ey=b.y-py;d=math.hypot(ex,ey)
  if .0001<d<b.r+2.5:
   nx,ny=ex/d,ey/d;b.x=px+nx*(b.r+2.5);b.y=py+ny*(b.r+2.5)
   wx,wy=(0,0) if pivot is None else (-omega*(py-pivot[1]),omega*(px-pivot[0]))
   self._reflect(b,nx,ny,wx,wy);return True
  return False
 def _bars(self):
  age=self.time-self.epoch;v=self.variant;out=[]
  if v in (5,6,7):
   angle=0 if v==5 else math.pi/2 if v==7 else age*.65+self.phase
   d=1.5+45.5*(.5+.5*math.cos(age*3.2));ux,uy=math.cos(angle),math.sin(angle)
   for j,sign in enumerate((-1,1)):
    cx=160+sign*d*ux;cy=160+sign*d*uy
    out.append((cx-uy*140,cy+ux*140,cx+uy*140,cy-ux*140,j,0,(cx,cy)))
  elif v in (8,9):
   for j in range(2):
    omega=1.2*(1 if j==0 else -1);a=self.phase+age*omega+j*math.pi
    out.append((160+30*math.cos(a),160+30*math.sin(a),160+112*math.cos(a),160+112*math.sin(a),j,omega,(160,160)))
  elif v==19:
   for j in range(4):
    y=65+j*60;shift=50*math.sin(age*1.2+j*math.pi/2)
    out.append((35,y,115+shift,y,j,0,None));out.append((180+shift,y,285,y,j,0,None))
  for j,(x,y,a) in enumerate(self.gates):
   a+=age*.65;out.append((x-18*math.cos(a),y-18*math.sin(a),x+18*math.cos(a),y+18*math.sin(a),j,0,None))
  return out
 def _press(self,b):
  v=self.variant
  if v not in (5,6,7):return
  age=self.time-self.epoch;angle=0 if v==5 else math.pi/2 if v==7 else age*.65+self.phase
  ux,uy=math.cos(angle),math.sin(angle);u=(b.x-160)*ux+(b.y-160)*uy;side=-(b.x-160)*uy+(b.y-160)*ux
  d=1.5+45.5*(.5+.5*math.cos(age*3.2))
  if d<b.r+2.5 and abs(u)<d+b.r+3 and abs(side)<129:
   if self._split(b):
    for child in self.balls[-2:]:
     sign=1 if child is self.balls[-1] else -1
     child.vx=-uy*sign*140;child.vy=ux*sign*140
 def _brick_step(self,b,oldx,oldy):
  if b.x-b.r<25:b.x=25+b.r;self._reflect(b,1,0)
  if b.x+b.r>295:b.x=295-b.r;self._reflect(b,-1,0)
  if b.y-b.r<27:
   if not any(t['hp'] for t in self.bricks) and 100<b.x<220:self._finish();return
   b.y=27+b.r;self._reflect(b,0,1)
  if b.y+b.r>284:
   b.y=284-b.r;self._reflect(b,0,-1)
   targets=[t for t in self.bricks if t['hp']]
   if targets:
    target=min(targets,key=lambda t:abs(t['x']-b.x));b.vx=(target['x']+14-b.x)*.85+self.rng.uniform(-35,35)
   b.vy=-max(120,abs(b.vy))
  for tile in self.bricks:
   if not tile['hp']:continue
   x,y=tile['x'],tile['y'];px=max(x,min(x+28,b.x));py=max(y,min(y+12,b.y))
   if self._point(b,px,py,0):
    tile['hp']-=1;self.stats['broken']+=1;self._event('brick_broken');self._burst(b.x,b.y,self._color(),6);break
 def _pairs(self):
  grid={};cell=22
  for b in self.balls:
   if not b.alive:continue
   key=(int(b.x//cell),int(b.y//cell))
   for xx in range(key[0]-1,key[0]+2):
    for yy in range(key[1]-1,key[1]+2):
     for other in grid.get((xx,yy),()):
      dx=b.x-other.x;dy=b.y-other.y;d=math.hypot(dx,dy)
      if .001<d<b.r+other.r:
       nx,ny=dx/d,dy/d;push=(b.r+other.r-d)/2
       b.x+=nx*push;b.y+=ny*push;other.x-=nx*push;other.y-=ny*push
       speed=(b.vx-other.vx)*nx+(b.vy-other.vy)*ny
       if speed<0:b.vx-=speed*nx;b.vy-=speed*ny;other.vx+=speed*nx;other.vy+=speed*ny
   grid.setdefault(key,[]).append(b)
 def step(self,dt=1/30):
  count=max(1,math.ceil(dt*120));h=dt/count
  for _ in range(count):
   self.time+=h
   for p in self.particles:p[0]+=p[2]*h;p[1]+=p[3]*h;p[3]+=90*h;p[4]-=h
   self.particles=[p for p in self.particles if p[4]>0]
   if self.finished_until:
    for b in self.balls:b.x+=b.vx*h;b.y+=b.vy*h
    if self.time>=self.finished_until:self.level+=1;self._reset()
    continue
   if (self.variant<5 or self.variant==29) and self.rings and max(r.r for r in self.rings)>117:
    factor=max(117/max(r.r for r in self.rings),math.exp(-.6*h))
    for ring in self.rings:ring.r*=factor
    for ball in self.balls:
     ball.x=160+(ball.x-160)*factor;ball.y=160+(ball.y-160)*factor
     ball.vx*=factor;ball.vy*=factor
     ball.trail=[(160+(x-160)*factor,160+(y-160)*factor) for x,y in ball.trail]
   if self.variant==4 and min(r.r for r in self.rings)>28:
    factor=max(28/min(r.r for r in self.rings),math.exp(-.035*h))
    for ring in self.rings:ring.r*=factor
   bars=self._bars()
   for b in list(self.balls):
    if not b.alive:continue
    oldx,oldy=b.x,b.y
    gravity=0 if self.variant==20 else 50 if self.variant in (5,6,7,8,9,27) else 125
    b.vx+=math.cos(self.gravity_angle)*gravity*h;b.vy+=math.sin(self.gravity_angle)*gravity*h
    b.x+=b.vx*h;b.y+=b.vy*h
    if self.variant==20:self._brick_step(b,oldx,oldy)
    else:
     self._press(b)
     for ring in (sorted(self.rings,key=lambda r:r.r)[:1] if self.variant<5 or self.variant==29 else list(self.rings)):
      if not b.alive:break
      self._ring_collision(b,ring,oldx,oldy)
     for x,y,a,c,j,omega,pivot in bars:
      if not b.alive:break
      if self._line(b,x,y,a,c,omega,pivot) and self.variant in (8,9):
       if self.variant==8:self._split(b)
       elif b.last_blade!=j and self.time-b.blade_time<1.5:self._split(b)
       b.last_blade=j;b.blade_time=self.time
     for x,y,r in self.fixed:self._point(b,x,y,r)
     for x,y,a,c in self.strings:self._line(b,x,y,a,c)
    if self.variant==15 and self.time-b.born>3.5:
     b.alive=False;x,y=b.x,b.y;distance=math.hypot(x-160,y-160)
     if distance<22:x,y=184,160
     self.fixed.append((x,y,b.r));self.fixed=self.fixed[-18:];self.stats['obstacles']+=1;self._event('new_obstacle');self._spawn()
    if self.variant==24:
     for j,coin in enumerate(self.coins):
      angle=self.phase+j*TAU/3+(self.time-self.epoch)*.55;coin[:]=[160+82*math.cos(angle),160+82*math.sin(angle)]
     for coin in self.coins[:]:
      if math.hypot(b.x-coin[0],b.y-coin[1])<b.r+10:self.coins.remove(coin);self.stats['keys']+=1;self._event('key_collected');self._burst(*coin,(255,205,60),6)
     if not self.coins:self.rings[0].gap=1.3
    if self.variant==25 and self.time>b.cooldown:
     for j,(x,y) in enumerate(self.portals):
      if math.hypot(b.x-x,b.y-y)<b.r+11:
       b.x,b.y=self.portals[1-j];b.vx,b.vy=-b.vy,b.vx;b.cooldown=self.time+.7;self._event('teleport');self._burst(x,y,self._color(j),8);break
    speed=math.hypot(b.vx,b.vy)
    if speed>360:b.vx*=360/speed;b.vy*=360/speed
    if math.hypot(b.x-160,b.y-160)>215 and not self.finished_until:
     b.alive=False;self._event('lost_ball_reset')
   self.balls=[b for b in self.balls if b.alive]
   if not self.balls and not self.finished_until:self._spawn()
   if len(self.balls)>1:self._pairs()
   if self.variant in (5,6,7,8,9,12,27) and not self.finished_until:
    for b in self.balls:
     dx,dy=b.x-160,b.y-160;distance=math.hypot(dx,dy);limit=self.rings[0].r-b.r-1.5
     if distance>limit:
      nx,ny=dx/distance,dy/distance;b.x=160+nx*limit;b.y=160+ny*limit;self._reflect(b,-nx,-ny)
  for b in self.balls:b.trail.append((b.x,b.y));b.trail=b.trail[-10:]
 def geometry(self):
  result=[]
  for ring in self.rings:
   angle,width=self._ring_gap(ring);start=angle+width/2;end=angle+TAU-width/2
   for j in range(48):
    a=start+(end-start)*j/48;c=start+(end-start)*(j+1)/48
    result.append((160+ring.r*math.cos(a),160+ring.r*math.sin(a),160+ring.r*math.cos(c),160+ring.r*math.sin(c),ring.uid))
  result.extend((x,y,a,c,None) for x,y,a,c,*_ in self._bars())
  return result
 def frame(self,scale=1):
  image=Image.new('RGB',(360*scale,320*scale),'#04060a');d=_Painter(image,scale)
  font=self.font
  age=self.time-self.epoch;v=self.variant
  if v==20:
   d.line((45,284,45,27,315,27,315,284),fill='#344257',width=2)
   for tile in self.bricks:
    if tile['hp']:d.rounded_rectangle((tile['x']+20,tile['y'],tile['x']+48,tile['y']+12),radius=3,fill=self._color(int(tile['x']//32)))
   if self.balls:
    x=self.balls[0].x;d.rounded_rectangle((x-7,284,x+47,290),radius=3,fill=self._color())
  else:
   for index,ring in enumerate(self.rings):
    box=(180-ring.r,160-ring.r,180+ring.r,160+ring.r);angle,width=self._ring_gap(ring);color=self._color(index)
    if v in (21,22):
     for j,hp in enumerate(self.tiles):
      if hp:d.arc(box,start=360*j/len(self.tiles)+1,end=360*(j+1)/len(self.tiles)-1,fill=self._color(j),width=3+hp)
    elif v==23:
     for j in range(3):d.arc(box,start=math.degrees(angle)+120*j+1,end=math.degrees(angle)+120*(j+1)-1,fill=self._color(j),width=5)
    else:d.arc(box,start=math.degrees(angle+width/2),end=math.degrees(angle+TAU-width/2),fill=color,width=3)
    if v==29:
     a=angle+width/2;d.text((180+ring.r*math.cos(a)-6,160+ring.r*math.sin(a)-5),'x'+str(2+(self.stats['escapes']+index)%2),font=font,fill=color)
   for x,y,a,c,j,omega,pivot in self._bars():d.line((x+20,y,a+20,c),fill=self._color(j+2),width=5)
   for x,y,r in self.fixed:d.ellipse((x+20-r,y-r,x+20+r,y+r),fill='#52657e',outline=self._color())
   for x,y,a,c in self.strings:d.line((x+20,y,a+20,c),fill=self._color(3),width=1)
   for x,y in self.coins:d.ellipse((x+13,y-7,x+27,y+7),outline='#ffcf3f',width=3)
   if v==25:
    for j,(x,y) in enumerate(self.portals):d.ellipse((x+9,y-11,x+31,y+11),outline=self._color(j+1),width=3)
  for b in self.balls:
   color=(245,250,255) if age<.05 or v!=23 and v!=28 else self._color(b.team)
   for i,(x,y) in enumerate(b.trail):
    r=b.r*(i+1)/max(1,len(b.trail))*.7;c=tuple(int(k*(i+1)/max(1,len(b.trail))*.45) for k in color)
    d.ellipse((x+20-r,y-r,x+20+r,y+r),fill=c)
   d.ellipse((b.x+20-b.r,b.y-b.r,b.x+20+b.r,b.y+b.r),fill=color)
  for x,y,vx,vy,life,color in self.particles:d.ellipse((x+19,y-1,x+21,y+1),fill=color)
  image=ImageChops.add(image,image.filter(ImageFilter.GaussianBlur(2*scale)))
  d=_Painter(image,scale)
  if v in (5,6,7,8,9,10,11,27,29):status=f'BALLS {len(self.balls):02}   SPLITS {self.stats["splits"]:02}   OUT {self.stats["escapes"]:02}'
  elif v==24:status=f'KEYS {self.stats["keys"]}/3   OUT {self.stats["escapes"]:02}'
  elif v in (20,21,22):status=f'BROKEN {self.stats["broken"]:02}   OUT {self.stats["escapes"]:02}'
  else:status=f'OUT {self.stats["escapes"]:02}   LEVEL {self.level:02}   HITS {self.stats["collisions"]:02}'
  d.text((14,7),status,font=font,fill='#b9c9df')
  if self.finished_until:d.text((135,299),'NEXT ROUND',font=font,fill='#d1dff8')
  return image
