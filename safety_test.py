"""Actual frames and data-retention checks for regressions missed by duration tests."""
import sys
if sys.stdout is not None and hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
import json
import subprocess
import tempfile
import threading
import time
import queue as queue_module
from types import SimpleNamespace
import studio_tools
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import bot,captions,ranges,segments
from platform_utils import processing_lock

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    for folder in ('input','long_input','banner','output'):(root/folder).mkdir()
    with patch.object(bot,'ROOT',root),patch.object(captions,'ROOT',root),patch.object(ranges,'ROOT',root):
        f=bot.imageio_ffmpeg.get_ffmpeg_exe();source=root/'long_input/colors.mp4';ad=root/'banner/ad.png'
        Image.new('RGB',(90,30),'white').save(ad)
        subprocess.run([f,'-v','error','-y','-f','lavfi','-i','color=red:s=160x240:d=2','-f','lavfi','-i','color=lime:s=160x240:d=2','-f','lavfi','-i','color=blue:s=160x240:d=2','-filter_complex','[0:v][1:v][2:v]concat=n=3:v=1:a=0','-c:v','libx264',str(source)],check=True)
        ranges.save(source,2,4,6)
        assert not segments.plan(root,5,False,threading.Event(),lambda *args:None)
        part=next((root/'input').glob('*.clip.json'));assert segments.read(part)['start']==2
        bot.main(clip_seconds=5,options={'subtitles_enabled':False,'smart_cut':False,'encoder':'cpu'})
        output=next((root/'output').glob('*.mp4'));frame=root/'frame.png'
        subprocess.run([f,'-v','error','-y','-i',str(output),'-frames:v','1',str(frame)],check=True)
        pixel=Image.open(frame).convert('RGB').getpixel((80,10));assert pixel[1]>200 and pixel[0]<30 and pixel[2]<30,pixel
        assert source.exists()
        with processing_lock(root):
            for action in (lambda:bot.main(),lambda:ranges.save(source,0,1,6)):
                try:action()
                except ValueError:pass
                else:raise AssertionError('A second writer entered an active project')
        before=source.read_bytes()
        try:bot.dispose_source(source,'invalid')
        except ValueError:pass
        else:raise AssertionError('Unknown policy was treated as delete')
        assert source.read_bytes()==before
        ranges.save(source,0,6,6)
        (root/'ranges.json').write_text('[]',encoding='utf-8')
        try:ranges.get(source)
        except ValueError:pass
        else:raise AssertionError('Corrupted ranges were silently dropped')
        (root/'ranges.json').unlink()
        # One broken transcript must leave its source and let the next file finish.
        bad=root/'input/a-bad.mp4';good=root/'input/b-good.mp4'
        bad.write_bytes(before);good.write_bytes(before)
        captions.transcript_path(bad).write_text('null',encoding='utf-8')
        (root/'input/directory.mp4').mkdir()
        bot.main(mode='banner',options={'encoder':'cpu'})
        assert bad.exists() and not good.exists()
        assert bot.result_path(good.name).is_file()
        queue=json.loads((root/'queue.json').read_text(encoding='utf-8'))
        assert queue['status']=='errors' and queue['current'] is None
        # Filenames containing apostrophes and odd video sizes must render too.
        odd=root/'odd.mkv';ass=root/"O'Connor.ass";odd_out=root/'odd.mp4'
        subprocess.run([f,'-v','error','-y','-f','lavfi','-i','color=blue:s=162x242:d=1,format=yuv444p,crop=161:241','-c:v','ffv1',str(odd)],check=True)
        captions.write_ass([(0,.8,'test')],ass)
        result=bot.render_export(bot.command(odd,ad,odd_out,ass,{'encoder':'cpu'}),6,lambda value:None)
        assert result.returncode==0,result.stderr
        # Do not delete a long original if an already completed output is corrupt.
        manifest={'colors.mp4':{'stamp':[source.stat().st_size,source.stat().st_mtime_ns],'parts':['completed.mp4']}}
        (root/'split_processed.json').write_text(json.dumps(manifest),encoding='utf-8')
        (root/'processed.json').write_text(json.dumps({'completed.mp4':'key'}),encoding='utf-8')
        bot.result_path('completed.mp4').write_bytes(b'not a video')
        assert bot.cleanup_long_sources('delete') and source.exists()
        (root/'split_processed.json').unlink()
        bad.unlink()
        cached=root/'input/cached.mp4';cached.write_bytes(before)
        settings={'subtitles_enabled':False,'encoder':'cpu','source_policy':'keep'}
        bot.main(mode='banner',options=settings)
        result=bot.result_path(cached.name);result.write_bytes(b'broken result')
        bot.main(mode='banner',options=settings)
        assert bot.info(result)[0]>6 and cached.exists()
        rotation=root/'game_rotation.json'
        import gameplay
        gameplay.peek(root,'read-only');stamp=rotation.stat().st_mtime_ns
        gameplay.peek(root,'read-only');assert rotation.stat().st_mtime_ns==stamp
        stop=threading.Event();stop.set()
        try:gameplay.generate(root/'cancelled.mp4',30,0,1,stop)
        except (OSError,ValueError):pass
        else:raise AssertionError('Cancelled animation continued')
        start=time.monotonic()
        stalled=bot.render([f,'-v','error','-f','lavfi','-i','color=s=64x96','-vf','select=0','-an','-f','null','-'],1,lambda value:None,stall_timeout=.3)
        assert stalled.returncode and time.monotonic()-start<5 and 'Кодировщик' in stalled.stderr
        external=root/'external.mp4';external.write_bytes(b'0'*(8*1024*1024))
        app=SimpleNamespace(mode=SimpleNamespace(get=lambda:'Баннер + субтитры'),messages=queue_module.Queue(),is_busy=lambda:False)
        app.report_progress=lambda *args:app.tool_stop.set()
        studio_tools.import_files(app,[external]);app.tool_worker.join(timeout=5)
        assert not app.tool_worker.is_alive() and not (root/'input/external.mp4').exists()
        assert not list((root/'input').glob('*.copying')) and external.exists()
        app.report_progress=lambda *args:None
        studio_tools.import_files(app,[external]);app.tool_worker.join(timeout=5)
        assert (root/'input/external.mp4').read_bytes()==external.read_bytes()
print('PASS exact selected frames, exclusive writers, bad-cache isolation, odd sizes, quoted paths and safe cleanup')
