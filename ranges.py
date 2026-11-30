"""Selections are bound to the exact source file, never to its name alone."""
import json
import math
from pathlib import Path
from platform_utils import ROOT,processing_lock

def get(video):
    video=Path(video)
    if str(video).endswith('.clip.json'):return None
    path=ROOT/'ranges.json'
    if not path.exists():return None
    try:
        records=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(records,dict):raise ValueError()
        data=records.get(str(video.resolve()))
        if data is not None:
            if not isinstance(data,dict) or (not isinstance(data.get('stamp'),list) or len(data['stamp'])!=2 or any(type(x) is not int or x<0 for x in data['stamp'])):raise ValueError()
            start,end=data['start'],data['end']
            if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (start,end)) or not 0<=start<end:raise ValueError()
            if data['stamp']==[video.stat().st_size,video.stat().st_mtime_ns]:return data
    except (ValueError,TypeError,KeyError) as error:raise ValueError('Повреждены настройки выбранных отрезков (ranges.json). Исходники сохранены.') from error
    return None

def save(video,start,end,duration):
    with processing_lock(ROOT):return _save(video,start,end,duration)

def _save(video,start,end,duration):
    if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (start,end,duration)) or not 0<=start<end<=duration+.01:
        raise ValueError('Начало должно быть раньше конца и внутри видео')
    path=ROOT/'ranges.json';data=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if not isinstance(data,dict):raise ValueError('Некорректный файл ranges.json')
    key=str(Path(video).resolve())
    end=min(end,duration)
    if abs(start)<1e-9 and abs(end-duration)<1e-9:data.pop(key,None)
    else:data[key]={'start':start,'end':end,'stamp':[Path(video).stat().st_size,Path(video).stat().st_mtime_ns]}
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
