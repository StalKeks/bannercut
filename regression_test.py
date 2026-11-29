import sys
if sys.stdout is not None and hasattr(sys.stdout,'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
import tempfile
import threading
import time
from pathlib import Path
import bot
import captions

with tempfile.TemporaryDirectory() as directory:
    directory=Path(directory)
    path=directory/'colors.ass'
    captions.write_ass([(0,1,'test')],path,'#000000','#FF0000')
    style=next(line for line in path.read_text(encoding='utf-8-sig').splitlines() if line.startswith('Style:'))
    fields=style.split(',')
    assert fields[3]=='&H00000000' and fields[5]=='&H000000FF',style
    stop=threading.Event()
    timer=threading.Timer(.3,stop.set);timer.start()
    start=time.monotonic()
    result=bot.render([bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-re','-f','lavfi','-i','color=s=160x240:d=30','-f','null','-'],30,lambda value:None,stop)
    timer.join()
    assert result.returncode!=0 and time.monotonic()-start<5
print('PASS black text retains color, outline differs, active FFmpeg cancels promptly')

# Direct segments must survive a failed part without deleting the long original.
import json
from unittest.mock import patch
from types import SimpleNamespace
import wave
import subprocess

with tempfile.TemporaryDirectory() as directory:
    directory=Path(directory)
    previous_root, previous_captions_root, previous_model=bot.ROOT,captions.ROOT,captions._model
    bot.ROOT=captions.ROOT=directory
    try:
        for folder in ('input','output','banner','long_input'):(directory/folder).mkdir()
        ffmpeg=bot.imageio_ffmpeg.get_ffmpeg_exe()
        for name,duration in [('long_input/source.mp4',6),('banner/ad.mp4',1)]:
            subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i',f'color=s=160x240:d={duration}','-f','lavfi','-i',f'sine=frequency=440:duration={duration}','-y',str(directory/name)],check=True)
        class Model:
            durations=[]
            def transcribe(self,audio,**kwargs):
                with wave.open(audio) as wav:self.durations.append(wav.getnframes()/wav.getframerate())
                word=SimpleNamespace(start=0,end=.5,word='test')
                return iter([SimpleNamespace(words=[word])]),None
        captions._model=Model()
        original_render=bot.render
        def fail_second(args,*rest,**kwargs):
            if 'part002' in str(args[-1]):return subprocess.CompletedProcess(args,1,stderr='Injected failure')
            return original_render(args,*rest,**kwargs)
        with patch('bot.render',side_effect=fail_second):
            bot.main(clip_seconds=5,options={'smart_cut':False,'source_policy':'delete'})
        source=directory/'long_input/source.mp4'
        assert source.exists()
        assert len(list((directory/'output').glob('*.mp4')))==1
        first=next((directory/'output').glob('*.mp4'));stamp=first.stat().st_mtime_ns
        assert not list((directory/'input').glob('*.mp4'))
        bot.main(clip_seconds=5,options={'smart_cut':False,'source_policy':'delete'})
        assert first.stat().st_mtime_ns==stamp
        assert not source.exists()
        assert len(list((directory/'output').glob('*.mp4')))==2
        assert json.loads((directory/'queue.json').read_text(encoding='utf-8'))['status']=='completed'
        assert all(abs(a-b)<.1 for a,b in zip(captions._model.durations,[5,1])),captions._model.durations
    finally:
        bot.ROOT,captions.ROOT,captions._model=previous_root,previous_captions_root,previous_model
print('PASS direct segments, exact audio windows, failed-part recovery and original retention')

from subtitle_editor import group_words, edited_words
groups=group_words([(0,.5,"one"),(.5,1,"two"),(1,1.5,"three")])
words=edited_words(groups,["new words"])
assert words==[(0,.75,"new"),(.75,1.5,"words")]
assert edited_words(groups,[""])==[]
print("PASS subtitle text editing preserves protected group boundaries")

original=[(0,.2,"one"),(.4,.6,"two"),(.8,1,"three")]
groups=group_words(original)
assert edited_words(groups,["one fixed three"],original)==[(0,.2,"one"),(.4,.6,"fixed"),(.8,1,"three")]
print("PASS text correction keeps original word timing when word count is unchanged")
