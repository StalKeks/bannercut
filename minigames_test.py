"""Check actual gameplay events, collision rules, deterministic runs and population limits."""
import math
from minigames import Simulation

def advance(sim,seconds):
 for _ in range(round(seconds*30)):sim.step()

# Touching a solid ring bounces; only full passage through its gap removes it.
s=Simulation(0,1729);r=s.rings[0];r.angle=0;r.omega=0
b=s.balls[0];b.x=160;b.y=160+r.r-4;b.vx=0;b.vy=100
s._ring_collision(b,r,160,b.y-2)
assert s.stats['escapes']==0 and len(s.rings)==4 and b.vy<0
b.x=160+r.r+b.r+3;b.y=160
s._ring_collision(b,r,160+r.r-1,160)
assert s.stats['escapes']==1 and s.stats['obstacles']==5 and len(s.rings)==4
assert r not in s.rings

# A real pinch produces two live, smaller children; their cooldown prevents instant explosion.
s=Simulation(5,1729);s.time=math.pi/3.2;b=s.balls[0];b.cooldown=0
s._press(b);children=[x for x in s.balls if x.alive]
assert len(children)==2 and all(x.r<b.r for x in children)
assert not s._split(children[0]) and s.stats['splits']==1
# Free flight before the jaws close must not split anything.
s=Simulation(5,1729);s._press(s.balls[0]);assert s.stats['splits']==0

# Escape multipliers create their replacements at the center.
for v,count in [(10,2),(11,3)]:
 s=Simulation(v,1729);s._escape(s.balls[0],s.rings[0]);children=[b for b in s.balls if b.alive]
 assert len(children)==count and all((b.x,b.y)==(160,160) for b in children)

for v in range(30):
 s=Simulation(v,1729);t=Simulation(v,1729)
 for frame in range(1800):
  s.step()
  assert 1<=sum(b.alive for b in s.balls)<=96,(v,frame)
  assert len(s.particles)<=450 and len(s.rings)<=4
  assert all(math.isfinite(n) for b in s.balls for n in (b.x,b.y,b.vx,b.vy,b.r))
  if frame<90:t.step()
  if frame==89:assert s.frame().tobytes()==t.frame().tobytes(),v
 assert not any(name=='lost_ball_reset' for _,name in s.events),(v,'escaped physics bounds')
 if v<5 or v in (10,11,13,14,19,21,22,23,25,26,28,29):assert s.stats['escapes']>0,(v,s.stats)
 if v in (5,6,7,8,9,27,29):assert s.stats['splits']>0,(v,s.stats)
 if v in (15,16,17,18):assert s.stats['obstacles']>1,(v,s.stats)
 if v==20:assert s.stats['broken']>=10
 if v==24:assert any(name=='key_collected' for _,name in s.events) or s.stats['rounds']>0
print('PASS all 30 event-driven scenes: exits, replacements, real pinches, multipliers, deterministic physics and bounded populations')

# Completing a ring never teleports surviving geometry or the escaping ball.
s=Simulation(0,1729);ring=s.rings[0];survivors={r.uid:r.r for r in s.rings[1:]}
b=s.balls[0];position=(b.x,b.y);s._escape(b,ring)
assert (b.x,b.y)==position
assert all(r.r==survivors[r.uid] for r in s.rings if r.uid in survivors)
for _ in range(120):
 old={r.uid:r.r for r in s.rings};s.step(1/60)
 assert all(abs(r.r-old[r.uid])<old[r.uid]*.011 for r in s.rings if r.uid in old)
assert s.frame(scale=2).size==(720,640)
from PIL import ImageFont
assert isinstance(s.font,ImageFont.ImageFont),'HUD must not load a conflicting FreeType library on macOS'

# Repeated exports reuse the master; corrupted or too-short masters are replaced.
import tempfile,threading
from pathlib import Path
from unittest.mock import patch
import gameplay
with tempfile.TemporaryDirectory() as directory,patch.object(gameplay,'BASE_ROOT',Path(directory)):
 calls=[]
 def render(path,length,*args):calls.append(length);path.write_bytes(b'complete-master'+bytes([len(calls)]))
 with patch.object(gameplay,'_render',side_effect=render):
  first=Path(directory)/'a.mp4';second=Path(directory)/'b.mp4'
  gameplay.generate(first,3,0,1729);gameplay.generate(second,2,0,1729)
  assert calls==[5] and first.read_bytes()==second.read_bytes()
  master=next((Path(directory)/'game-cache').rglob('0-1729.mp4'));master.write_bytes(b'corrupted')
  gameplay.generate(second,3,0,1729);assert calls==[5,5]
  gameplay.generate(second,6,0,1729);assert calls==[5,5,10]
 stop=threading.Event();stop.set()
 try:gameplay.generate(second,6,0,1729,stop)
 except ValueError:pass
 else:raise AssertionError('Cancelled cache copy must not succeed')
print('PASS smooth ring transitions, native 720x640 drawing, reusable masters, cache integrity and cancellation')
