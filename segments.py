import hashlib
import json
from pathlib import Path
import quality
import ranges
import math


def is_segment(path):return str(path).endswith('.clip.json')


def read(path):
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        source=Path(data['source']);start,duration=data['start'],data['duration']
        if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (start,duration)) or start<0 or duration<=0:raise ValueError()
    except (ValueError,TypeError,KeyError) as error:raise ValueError('Некорректное задание: '+Path(path).name) from error
    if [source.stat().st_size,source.stat().st_mtime_ns]!=data['stamp']:
        raise ValueError('Длинный исходник изменился после планирования')
    return data


def input_args(path,offset=0):
    if not is_segment(path):
        selected=ranges.get(path)
        return (['-ss',str(selected['start']+offset),'-t',str(max(.01,selected['end']-selected['start']-offset))] if selected else ['-ss',str(offset)] if offset else [])+['-i',str(path)]
    data=read(path)
    return ['-ss',str(data['start']+offset),'-t',str(max(.01,data['duration']-offset)),'-i',data['source']]


def plan(root, seconds, smart, stop, progress):
    from bot import VIDEO, info, result_path
    root=Path(root);manifest=root/'split_processed.json'
    state=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    errors=[]
    def available(name):
        path=root/'input'/name
        if is_segment(name) and path.is_file():
            try:read(path);return True
            except (OSError,ValueError):return False
        return quality.cached_output(path,stop) or quality.cached_output(result_path(name),stop)
    for source in (root/'long_input').iterdir():
        if not source.is_file() or source.suffix.lower() not in VIDEO:continue
        if stop.is_set():break
        try:
            stamp=[source.stat().st_size,source.stat().st_mtime_ns]
            selected=ranges.get(source)
            signature=(source.name,stamp,seconds,smart,'direct-v2' if selected else 'direct-v1')
            key=hashlib.sha256(repr(signature+(selected,) if selected else signature).encode()).hexdigest()
            entry=state.get(source.name)
            legacy=hashlib.sha256(repr((source.name,tuple(stamp),seconds,smart,'smart-v2')).encode()).hexdigest()
            if not selected and isinstance(entry,dict) and entry.get('key')==legacy and all(available(p) for p in entry['parts']):continue
            if isinstance(entry,dict) and entry.get('key')==key and all(available(p) for p in entry['parts']):continue
            progress(0,'Планирование: '+source.name,0,0)
            if isinstance(entry,dict) and entry.get('key')!=key:
                for old in entry.get('parts',[]):
                    if is_segment(old) and Path(old).name==old:(root/'input'/old).unlink(missing_ok=True)
            offset=selected['start'] if selected else 0
            cuts=[value+offset for value in quality.boundaries(source,info(source)[0],seconds,smart,stop)]
            parts=[]
            for index,(start,end) in enumerate(zip(cuts,cuts[1:])):
                name=f'{source.stem}_{key[:8]}_part{index+1:03d}.clip.json'
                parts.append(name)
                path=root/'input'/name
                if available(name):continue
                data={'source':str(source.resolve()),'stamp':stamp,'start':start,'duration':end-start}
                temporary=path.with_suffix('.tmp')
                temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
            state[source.name]={'key':key,'stamp':stamp,'parts':parts,'partial':bool(selected)}
            temporary=manifest.with_suffix('.tmp');temporary.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8');temporary.replace(manifest)
        except (OSError,ValueError) as error:errors.append(source.name+': '+str(error))
    return errors
