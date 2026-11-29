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
