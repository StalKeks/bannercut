import hashlib
import json
from pathlib import Path
import quality


def is_segment(path):return str(path).endswith('.clip.json')


def read(path):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    source=Path(data['source'])
    if [source.stat().st_size,source.stat().st_mtime_ns]!=data['stamp']:
        raise ValueError('Длинный исходник изменился после планирования')
    if data['start']<0 or data['duration']<=0:raise ValueError('Некорректный интервал')
    return data


def input_args(path):
    if not is_segment(path):return ['-i',str(path)]
    data=read(path)
    return ['-ss',str(data['start']),'-t',str(data['duration']),'-i',data['source']]


def plan(root, seconds, smart, stop, progress):
    from bot import VIDEO, info, result_path
    root=Path(root);manifest=root/'split_processed.json'
    state=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    errors=[]
    for source in (root/'long_input').iterdir():
        if source.suffix.lower() not in VIDEO:continue
        if stop.is_set():break
        try:
            stamp=[source.stat().st_size,source.stat().st_mtime_ns]
            key=hashlib.sha256(repr((source.name,stamp,seconds,smart,'direct-v1')).encode()).hexdigest()
            entry=state.get(source.name)
            legacy=hashlib.sha256(repr((source.name,tuple(stamp),seconds,smart,'smart-v2')).encode()).hexdigest()
            if isinstance(entry,dict) and entry.get('key')==legacy and all((root/'input'/p).exists() or result_path(p).exists() for p in entry['parts']):continue
            if isinstance(entry,dict) and entry.get('key')==key and all((root/'input'/p).exists() or result_path(p).exists() for p in entry['parts']):continue
            progress(0,'Планирование: '+source.name,0,0)
            cuts=quality.boundaries(source,info(source)[0],seconds,smart,stop)
            parts=[]
            for index,(start,end) in enumerate(zip(cuts,cuts[1:])):
                name=f'{source.stem}_{key[:8]}_part{index+1:03d}.clip.json'
                parts.append(name)
                path=root/'input'/name
                if path.exists() or result_path(name).exists():continue
                data={'source':str(source.resolve()),'stamp':stamp,'start':start,'duration':end-start}
                temporary=path.with_suffix('.tmp')
                temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
            state[source.name]={'key':key,'stamp':stamp,'parts':parts}
            temporary=manifest.with_suffix('.tmp');temporary.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8');temporary.replace(manifest)
        except (OSError,ValueError) as error:errors.append(source.name+': '+str(error))
    return errors
