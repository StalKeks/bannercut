"""Selections are bound to the exact source file, never to its name alone."""
import json
import math
from pathlib import Path
from platform_utils import ROOT

def get(video):
    video=Path(video)
    if str(video).endswith('.clip.json'):return None
    path=ROOT/'ranges.json'
    if not path.exists():return None
    data=json.loads(path.read_text(encoding='utf-8')).get(str(video.resolve()))
    if data and data['stamp']==[video.stat().st_size,video.stat().st_mtime_ns]:return data
    return None

def save(video,start,end,duration):
    if not all(math.isfinite(x) for x in (start,end,duration)) or not 0<=start<end<=duration+.01:
        raise ValueError('Начало должно быть раньше конца и внутри видео')
    path=ROOT/'ranges.json';data=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    key=str(Path(video).resolve())
    if start<.01 and abs(end-duration)<.05:data.pop(key,None)
    else:data[key]={'start':start,'end':end,'stamp':[Path(video).stat().st_size,Path(video).stat().st_mtime_ns]}
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
