import json
import re
import subprocess
from pathlib import Path
import imageio_ffmpeg


def run(args, stop=None):
    if stop is not None:
        from bot import render
        result=render([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner',*args],1,lambda value:None,stop)
        if stop.is_set():raise ValueError('Задача отменена')
        return result
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def boundaries(video, duration, target, smart=True, stop=None):
    pauses=[]
    if smart:
        from segments import input_args
        result=run([*input_args(video),'-vn','-af','silencedetect=noise=-32dB:d=0.25','-f','null','-'],stop)
        starts=re.findall(r'silence_start: ([0-9.]+)',result.stderr)
        ends=re.findall(r'silence_end: ([0-9.]+)',result.stderr)
        pauses=[(float(a)+float(b))/2 for a,b in zip(starts,ends)]
    cuts=[0.0]
    while duration-cuts[-1]>target+0.05:
        expected=cuts[-1]+target
        candidates=[p for p in pauses if abs(p-expected)<=min(4,target*.15) and p>cuts[-1]+1]
        cut=min(candidates,key=lambda p:abs(p-expected)) if candidates else expected
        cuts.append(cut)
    if duration-cuts[-1]<0.05 and len(cuts)>1:cuts.pop()
    return cuts+[duration]


def validate(path, expected, stop=None):
    result=run(['-v','error','-xerror','-i',str(path),'-map','0:v:0','-map','0:a?','-f','null','-'],stop)
    if result.returncode or not Path(path).is_file() or Path(path).stat().st_size==0:
        raise ValueError('Результат повреждён: '+result.stderr[-600:])
    from bot import info
    if abs(info(path)[0]-expected)>max(.5,expected*.01):
        raise ValueError('Длительность результата не совпадает с ожидаемой')


def save_queue(root, data):
    path=Path(root)/'queue.json'
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(path)


def cached_output(path,stop=None):
    path=Path(path)
    if not path.is_file() or path.stat().st_size==0:return False
    try:
        from bot import info
        validate(path,info(path,False)[0],stop)
        return True
    except (OSError,ValueError):
        if stop is not None and stop.is_set():raise ValueError('Проверка отменена')
        return False
