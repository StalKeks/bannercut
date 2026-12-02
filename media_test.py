"""Check rotation, real compositing, partial-source safety and hardware fallback."""
import sys
if sys.stdout is not None and hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
import json
import subprocess
import tempfile
import threading
import math
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import bot,captions,encoding,gameplay,ranges,segments

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    for folder in ('input','long_input','output','banner'):(root/folder).mkdir()
    first=gameplay.peek(root,'first');assert gameplay.peek(root,'first')==first
    assert gameplay.reserve(root,'first')==first
    selections=[first]+[gameplay.reserve(root,str(i)) for i in range(59)]
    assert len({a[0] for a in selections[:30]})==30
    assert len({a[0] for a in selections[30:]})==30
    assert selections[29][0]!=selections[30][0]
    for i in range(59):assert gameplay.reserve(root,str(i))==selections[i+1]
    hashes=set()
    for variant in range(30):
        sim=gameplay.Simulation(variant,1729)
        assert (sim.x,sim.y)==(160,160)
        for x,y,a,b,_ in sim.geometry():
            dx=a-x;dy=b-y;u=max(0,min(1,((160-x)*dx+(160-y)*dy)/max(.0001,dx*dx+dy*dy)))
            assert math.hypot(160-x-u*dx,160-y-u*dy)>=8,(variant,x,y,a,b)
        for _ in range(60):sim.step()
        hashes.add(sim.frame().tobytes())
    assert len(hashes)==30
    f=bot.imageio_ffmpeg.get_ffmpeg_exe()
    source=root/'long_input/source.mp4';ad=root/'banner/ad.mp4'
    for path,color,duration in ((source,'blue',8),(ad,'red',1)):
        subprocess.run([f,'-v','error','-y','-f','lavfi','-i',f'color={color}:s=160x240:d={duration}',str(path)],check=True)
    with patch.object(bot,'ROOT',root),patch.object(ranges,'ROOT',root),patch.object(captions,'ROOT',root):
        ranges.save(source,2,7,8)
        assert bot.info(source)[0]==5 and bot.info(source,False)[0]==8
        args=segments.input_args(source,offset=1);assert args[:4]==['-ss','3','-t','4']
        canvas=bot.canvas_filters
        def unknown_rate(options):
            filters,label=canvas(options)
            return filters+[f'[{label}]setpts=PTS:strip_fps=1[vfr]'],'vfr'
        with patch.object(bot,'canvas_filters',side_effect=unknown_rate):
            bot.main(clip_seconds=5,options={'subtitles_enabled':False,'gameplay':True,'encoder':'cpu','smart_cut':False})
        output=next((root/'output').glob('*.mp4'))
        assert source.exists(),'Partial export must never delete the full original'
        assert abs(bot.info(output)[0]-6)<.1
        probe=subprocess.run([f,'-i',str(output)],capture_output=True,encoding='utf-8',errors='replace')
        assert '60 fps' in probe.stderr,probe.stderr
        assert json.loads((root/'queue.json').read_text(encoding='utf-8'))['status']=='completed'
        frame=root/'out.png'
        subprocess.run([f,'-v','error','-y','-i',str(output),'-frames:v','1',str(frame)],check=True)
        image=Image.open(frame);assert image.size==(720,1280)
        assert image.getpixel((360,100))[2]>150
        assert max(image.getpixel((0,1200))[:3])<30
        white=[(i%720,i//720+640) for i,c in enumerate(image.crop((0,640,720,1280)).convert('RGB').getdata()) if min(c)>230]
        assert white
        assert abs(sum(x for x,y in white)/len(white)-360)<2
        assert abs(sum(y for x,y in white)/len(white)-960)<2
        ad_frame=root/'advert.png'
        subprocess.run([f,'-v','error','-y','-ss','3','-i',str(output),'-frames:v','1',str(ad_frame)],check=True)
        center=Image.open(ad_frame).getpixel((360,640))
        assert center[0]>180 and center[2]<70,('Advertisement picture disappeared with unknown frame rate',center)
        source2=root/'input/short.mp4';source2.write_bytes(source.read_bytes());ranges.save(source2,1,2,8)
        bot.main(mode='banner',options={'subtitles_enabled':False,'encoder':'cpu'})
        assert source2.exists(),'Selected short source must survive delete policy'
    gpu=['ffmpeg','-c:v','h264_nvenc','-cq','20','-pix_fmt','yuv420p','out.mp4']
    calls=[]
    def fake(args,*rest):
        calls.append(args);return subprocess.CompletedProcess(args,1 if len(calls)==1 else 0,stderr='Unavailable GPU')
    with patch.object(bot,'render',side_effect=fake):
        assert bot.render_export(gpu,1,lambda value:None).returncode==0
    assert calls[1][calls[1].index('-c:v')+1]=='libx264'
    with patch.object(bot,'render',return_value=subprocess.CompletedProcess(gpu,1,stderr='cancelled')) as render:
        stop=threading.Event();stop.set();bot.render_export(gpu,1,lambda value:None,stop);assert render.call_count==1
print('PASS 30 distinct scenes, persistent shuffle, range-aware exports, source safety and GPU fallback')
