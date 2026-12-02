import hashlib
import json
import math
import tempfile
import re
import subprocess
import time
import quality
import segments
import ranges
import encoding
import threading
from pathlib import Path

import imageio_ffmpeg

from platform_utils import ROOT, RESOURCE
VIDEO = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v'}
IMAGE = {'.png', '.jpg', '.jpeg', '.webp'}


def validate_options(options):
    if not isinstance(options,dict):raise ValueError('Некорректные настройки')
    for key,allowed in {'source_policy':('keep','archive','delete'),'encoder':('auto','cpu'),'format':('original','crop','blur'),'banner_position':('top','center','bottom','custom')}.items():
        if key in options and options[key] not in allowed:raise ValueError('Некорректная настройка: '+key)
    for key,low,high in [('banner_size',10,100),('banner_time',1,99),('font_size',24,120),('subtitle_margin',30,700),('banner_x',0,1),('banner_y',0,1)]:
        if key in options and (isinstance(options[key],bool) or not isinstance(options[key],(int,float)) or not math.isfinite(options[key]) or not low<=options[key]<=high):raise ValueError('Некорректная настройка: '+key)
    if 'highlight_color' in options:
        from captions import ass_color
        ass_color(options['highlight_color'])
    if 'font' in options and (not isinstance(options['font'],str) or not options['font'].strip() or any(c in options['font'] for c in ',\n\r')):raise ValueError('Некорректный шрифт')
    for key in ('gameplay','subtitles_enabled','smart_cut','normalize_audio','completion_sound','completion_popup'):
        if key in options and not isinstance(options[key],bool):raise ValueError('Некорректная настройка: '+key)


def result_path(name):
    if segments.is_segment(name):return ROOT/'output'/(name.removesuffix('.clip.json')+'.mp4')
    return ROOT/'output'/(name+'.mp4')


def info(path, apply_range=True):
    if segments.is_segment(path):
        data=segments.read(path)
        return data['duration'],info(data['source'])[1]
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-i', str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    match = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
    if not match:
        raise ValueError('Cannot read duration: ' + str(path))
    h, m, sec = map(float, match.groups())
    duration=h * 3600 + m * 60 + sec
    selection=ranges.get(path) if apply_range else None
    if selection and selection['end']>duration+.05:raise ValueError('Выбранный отрезок выходит за границы видео')
    return (selection['end']-selection['start'] if selection else duration), bool(re.search(r'^\s*Stream #\d+:\d+.*:\s*Audio:',r.stderr,re.MULTILINE))


def canvas_filters(options):
    source = '0:v'
    prefix = []
    fmt = options.get('format', 'original')
    if options.get('gameplay',False):
        prefix=['[0:v]scale=720:640:force_original_aspect_ratio=decrease,pad=720:640:(ow-iw)/2:(oh-ih)/2,setsar=1[top]',
                f'[{options.get("_game_input",2)}:v]scale=720:640,setsar=1[game]' , '[top][game]vstack=inputs=2:shortest=1[formatted]']
        return prefix,'formatted'
    if fmt == 'crop':
        prefix += ['[0:v]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1[formatted]']
        source = 'formatted'
    elif fmt == 'blur':
        prefix += ['[0:v]split[back][front]', '[back]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,boxblur=20:2[blurred]', '[front]scale=720:1280:force_original_aspect_ratio=decrease[fit]', '[blurred][fit]overlay=(W-w)/2:(H-h)/2,setsar=1[formatted]']
        source = 'formatted'
    else:
        prefix += ['[0:v]scale=trunc(iw*sar/2)*2:trunc(ih/2)*2,setsar=1[formatted]']
        source = 'formatted'
    return prefix,source


def command(video, banner, output, captions=None, options=None):
    options = options or {}
    duration, has_audio = info(video)
    ad_duration, ad_audio = info(banner,False) if banner.suffix.lower() in VIDEO else (5, False)
    mid = max(0.05, min(duration - 0.05, duration * float(options.get('banner_time', 50)) / 100))
    fps=60 if options.get('gameplay') else 30
    prefix,source = canvas_filters(options)
    prefix += [f'[{source}]split[clean][caption_source]']
    source = 'caption_source'
    if captions is not None and options.get('subtitles_enabled',True):
        from captions import filter_path
        escaped = filter_path(captions)
        prefix += [f"[caption_source]ass=filename='{escaped}'[captioned]"]
        source = 'captioned'
    overlay_x=f'(W-w)*{float(options["banner_x"])}' if 'banner_x' in options else '(W-w)/2'
    overlay_y=f'(H-h)*{float(options["banner_y"])}' if 'banner_y' in options else {'top':'H*0.08','bottom':'H-h-H*0.08'}.get(options.get('banner_position'),'(H-h)/2')
    filters = prefix + [
        f'[{source}]split=2[first][last]',
        '[clean]null[still]',
        f'[first]trim=end={mid},setpts=PTS-STARTPTS,fps={fps},setsar=1[v0]',
        f'[still]trim=start={mid},setpts=PTS-STARTPTS,fps={fps},trim=end_frame=1,'
        f'tpad=stop_mode=clone:stop_duration={ad_duration},trim=duration={ad_duration},fps={fps},setsar=1[bg]',
        f'[last]trim=start={mid}:end={duration},setpts=PTS-STARTPTS,fps={fps},setsar=1[v2]',
        '[1:v]setpts=PTS-STARTPTS[ad]',
        f'[ad][bg]scale2ref=w=iw*{float(options.get("banner_size", 60))/100}:h=ow/mdar[small][background]',
        f'[background][small]overlay={overlay_x}:{overlay_y}:eof_action=repeat,trim=duration={ad_duration},setsar=1[v1]',
    ]
    if has_audio:
        filters += [f'[0:a]{"loudnorm=I=-16:TP=-1.5:LRA=11," if options.get("normalize_audio", True) else ""}asplit[a0][a2]',
                    f'[a0]atrim=end={mid},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[pre]',
                    f'[a2]atrim=start={mid},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[post]']
    else:
        filters += [f'anullsrc=r=48000:cl=stereo,atrim=duration={mid}[pre]',
                    f'anullsrc=r=48000:cl=stereo,atrim=duration={duration-mid}[post]']
    filters += ([f'[1:a]{"loudnorm=I=-16:TP=-1.5:LRA=11," if options.get("normalize_audio", True) else ""}atrim=duration={ad_duration},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[advert]']
                if ad_audio else [f'anullsrc=r=48000:cl=stereo,atrim=duration={ad_duration}[advert]'])
    filters += ['[v0][pre][v1][advert][v2][post]concat=n=3:v=1:a=1[out][audio]']
    loop = ['-loop', '1'] if banner.suffix.lower() in IMAGE else []
    return [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
            '-nostdin', '-y', *segments.input_args(video), *loop, '-i', str(banner),
            *(['-i',str(options['_game_path'])] if options.get('gameplay') else []),
            '-filter_complex', ';'.join(filters), '-map', '[out]', '-map', '[audio]',
            *encoding.arguments(options), '-pix_fmt', 'yuv420p', '-r',str(fps),'-fps_mode','cfr',
            '-c:a', 'aac', '-movflags', '+faststart', str(output)]


def render(args, duration, on_progress, stop=None, stall_timeout=120):
    if not math.isfinite(duration) or duration<=0:raise ValueError('Некорректная длительность рендера')
    args = args[:1] + ['-progress', 'pipe:1', '-nostats'] + args[1:]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors,
                                   text=True, encoding='utf-8', errors='replace',
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        done=threading.Event()
        activity=[time.monotonic()];stalled=[False];last_time=-1
        def cancel():
            while not done.wait(.1):
                stalled[0]=time.monotonic()-activity[0]>stall_timeout
                if stalled[0] or stop is not None and stop.is_set():
                    try:
                        process.terminate()
                        try:process.wait(timeout=3)
                        except subprocess.TimeoutExpired:process.kill()
                    except OSError:pass
                    return
        watcher=threading.Thread(target=cancel,daemon=True)
        watcher.start()
        try:
            for line in process.stdout:
                if line.startswith('out_time_us='):
                    try:elapsed=int(line.split('=')[1])
                    except ValueError:continue
                    if elapsed>last_time:activity[0]=time.monotonic();last_time=elapsed
                    on_progress(max(0,min(1,elapsed/1000000/duration)))
            process.wait()
        finally:
            done.set()
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=3)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            process.stdout.close();watcher.join(timeout=4)
        errors.seek(0)
        error=errors.read().decode('utf-8', errors='replace')
        if stalled[0]:error+=f'\nКодировщик не продвигается более {stall_timeout:g} секунд.'
        return subprocess.CompletedProcess(args, process.returncode, stderr=error)


def render_export(args,duration,on_progress,stop=None):
    result=render(args,duration,on_progress,stop)
    if result.returncode and args[args.index('-c:v')+1]!='libx264' and not (stop is not None and stop.is_set()):
        print('Видеокарта недоступна для этого ролика. Повтор на процессоре.',flush=True)
        return render(encoding.cpu_fallback(args),duration,on_progress,stop)
    return result


def dispose_source(video, policy):
    if policy not in ('keep','archive','delete'):raise ValueError('Неизвестное действие с исходниками')
    if policy == 'keep':
        return
    if policy == 'archive':
        archive = ROOT / 'archive' / video.parent.name
        archive.mkdir(parents=True, exist_ok=True)
        target = archive / video.name
        if target.exists():
            target = archive / (str(time.time_ns()) + '_' + video.name)
        video.replace(target)
    else:
        video.unlink()


def remove_processed_source(video, output, stamp, policy='delete'):
    if ranges.get(video):return False
    if not output.is_file() or output.stat().st_size == 0:
        return False
    if (video.stat().st_size, video.stat().st_mtime_ns) != stamp[:2]:
        return False
    try:
        dispose_source(video, policy)
    except OSError as error:
        print('Не удалось удалить исходник: ' + str(error), flush=True)
        return False
    return True


def split_long_videos(observed, clip_seconds=60, progress=None, smart=True, stop=None, options=None):
    progress = progress or (lambda *args: None)
    state_path = ROOT / 'split_processed.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    errors=[]
    sources = [p for p in (ROOT / 'long_input').iterdir() if p.is_file() and p.suffix.lower() in VIDEO]
    for source_index, video in enumerate(sources):
        if stop is not None and stop.is_set():break
        if not video.is_file() or video.suffix.lower() not in VIDEO:
            continue
        stamp = (video.stat().st_size, video.stat().st_mtime_ns)
        selected=ranges.get(video)
        signature=(video.name, stamp, clip_seconds, smart, "smart-v2")
        key=hashlib.sha256(repr(signature+(selected,) if selected else signature).encode()).hexdigest()
        entry = state.get(video.name)
        if entry == key or isinstance(entry, dict) and entry.get('key') == key:
            if isinstance(entry, str):
                duration, _ = info(video)
                entry = {'key': key, 'stamp': list(stamp),
                         'parts': [f'{video.stem}_{key[:8]}_part{i+1:03d}.mp4'
                                   for i in range(math.ceil(duration / clip_seconds))]}
                state[video.name] = entry
                state_path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
            if all((ROOT / 'input' / part).is_file() or
                   (result_path(part).is_file() and
                    result_path(part).stat().st_size > 0)
                   for part in entry['parts']):
                continue
            print('Восстановление отсутствующих частей: ' + video.name, flush=True)
        if observed.get(video.name) != stamp:
            observed[video.name] = stamp
            continue
        progress(source_index / max(1,len(sources)), 'Нарезка: ' + video.name, source_index, len(sources))
        print('Нарезка: ' + video.name, flush=True)
        try:
            duration, _ = info(video)
            # Stage all parts before exposing them to the banner processor.
            with tempfile.TemporaryDirectory(dir=ROOT) as directory:
                staged = []
                cuts = quality.boundaries(video, duration, clip_seconds, smart, stop)
                if selected:cuts=[value+selected['start'] for value in cuts]
                for index in range(len(cuts)-1):
                    if stop is not None and stop.is_set():raise ValueError('Нарезка отменена')
                    part = Path(directory) / f'{video.stem}_{key[:8]}_part{index+1:03d}.mp4'
                    args = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
                            '-nostdin', '-y', '-ss', str(cuts[index]), '-i', str(video),
                            '-t', str(cuts[index+1]-cuts[index]), '-map', '0:v:0', '-map', '0:a?',
                            *encoding.arguments(options or {}),
                            '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(part)]
                    part_duration = cuts[index+1]-cuts[index]
                    result = render_export(args, part_duration, lambda fraction: progress((source_index + (cuts[index]-(selected['start'] if selected else 0) + fraction*part_duration)/duration) / max(1,len(sources)), 'Нарезка: ' + video.name, source_index, len(sources)), stop)
                    if result.returncode:
                        raise ValueError(result.stderr)
                    staged.append(part)
                if (video.stat().st_size, video.stat().st_mtime_ns) != stamp:
                    continue
                for part in staged:
                    target = ROOT / 'input' / part.name
                    # Completed parts may already exist after an interrupted restart.
                    if not (ROOT / 'input' / part.name).is_file() and not ((ROOT / 'output' / (part.name + '.mp4')).is_file() and (ROOT / 'output' / (part.name + '.mp4')).stat().st_size > 0):
                        part.replace(target)
                state[video.name] = {'key': key, 'stamp': list(stamp), 'parts': [p.name for p in staged], 'partial':bool(selected)}
                saved = state_path.with_suffix('.tmp')
                saved.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
                saved.replace(state_path)
                print(f'Нарезано частей: {len(staged)}', flush=True)
                progress((source_index+1)/max(1,len(sources)), 'Нарезка: ' + video.name, source_index+1, len(sources))
        except (ValueError, OSError) as error:
            errors.append(video.name+': '+str(error))
            print('Ошибка нарезки: ' + str(error), flush=True)
    return errors


def cleanup_long_sources(policy='delete',stop=None):
    errors=[]
    path = ROOT / 'split_processed.json'
    if not path.exists():
        return errors
    state = json.loads(path.read_text(encoding='utf-8'))
    processed_path = ROOT / 'processed.json'
    processed = json.loads(processed_path.read_text(encoding='utf-8')) if processed_path.exists() else {}
    for name, entry in state.items():
        if stop is not None and stop.is_set():break
        if not isinstance(entry, dict) or not entry.get('parts') or entry.get('partial'):
            continue
        source = ROOT / 'long_input' / name
        if not source.is_file() or ranges.get(source):
            continue
        if [source.stat().st_size, source.stat().st_mtime_ns] != entry['stamp']:
            continue
        if all(part in processed and result_path(part).is_file()
               and result_path(part).stat().st_size > 0 for part in entry['parts']):
            try:
                if policy!='keep':
                    for part in entry['parts']:
                        result=result_path(part);quality.validate(result,info(result,False)[0],stop)
                    if stop is not None and stop.is_set():break
                dispose_source(source, policy)
                action={'keep':'Сохранён исходник: ','archive':'Архивирован исходник: '}.get(policy,'Удалён длинный исходник: ')
                print(action + name,flush=True)
            except (OSError,ValueError) as error:
                errors.append(name+': исходник сохранён; '+str(error))
                print('Не удалось удалить длинный исходник: ' + str(error), flush=True)
    return errors


def main(stop=None, clip_seconds=60, mode="all", text_color="#FFFFFF", outline_color="#000000", options=None, progress=None):
    from platform_utils import processing_lock
    with processing_lock(ROOT):
        try:return _main(stop,clip_seconds,mode,text_color,outline_color,options,progress)
        except Exception as error:
            try:
                path=ROOT/'queue.json';data=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
                data['status']='stopped' if stop is not None and stop.is_set() else 'errors';data['current']=None
                data.setdefault('errors',[]).append(str(error));quality.save_queue(ROOT,data)
            except (OSError,ValueError,TypeError,AttributeError):pass
            raise


def _main(stop=None, clip_seconds=60, mode="all", text_color="#FFFFFF", outline_color="#000000", options=None, progress=None):
    options = options or {}
    validate_options(options)
    progress = progress or (lambda *args: None)
    if mode not in ("all", "split", "banner"):
        raise ValueError("Неизвестный режим")
    import threading
    stop = stop or threading.Event()
    if not 5 <= clip_seconds <= 3600:
        raise ValueError("Длительность должна быть от 5 до 3600 секунд")
    for folder in ('input', 'banner', 'output', 'long_input'):
        (ROOT / folder).mkdir(exist_ok=True)
    state_path = ROOT / 'processed.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    queue = {'status':'running','mode':mode,'clip_seconds':clip_seconds,'options':options,'text_color':text_color,'outline_color':outline_color,'current':None,'completed':[], 'errors':[]}
    quality.save_queue(ROOT,queue)
    long_observed = {}
    print('Кодирование: '+encoding.arguments(options)[1],flush=True)
    print('Бот запущен. Видео: input; один баннер: banner; результат: output. Ctrl+C — выход.', flush=True)
    progress(0, 'Нарезка' if mode != 'banner' else 'Подготовка', 0, 0)
    if mode == 'all' and not options.get('only_names'):
        queue['errors'].extend(segments.plan(ROOT,clip_seconds,options.get('smart_cut',True),stop,progress))
    if mode == 'split':
        queue['errors'].extend(split_long_videos(long_observed, clip_seconds, progress, options.get('smart_cut', True), stop, options))
        if not stop.wait(2):
            queue['errors'].extend(split_long_videos(long_observed, clip_seconds, progress, options.get('smart_cut', True), stop, options))
    if mode == 'split':
        manifest_path=ROOT/'split_processed.json'
        manifest=json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
        for source in (ROOT/'long_input').iterdir():
            if not source.is_file() or source.suffix.lower() not in VIDEO or stop.is_set():continue
            entry=manifest.get(source.name,{})
            parts=entry.get('parts',[]) if isinstance(entry,dict) else []
            if parts and entry.get('stamp')==[source.stat().st_size,source.stat().st_mtime_ns] and all((ROOT/'input'/p).is_file() and (ROOT/'input'/p).stat().st_size>0 or result_path(p).is_file() and result_path(p).stat().st_size>0 for p in parts):queue['completed'].extend(parts)
            elif not any(e.startswith(source.name+':') for e in queue['errors']):queue['errors'].append(source.name+': файл ещё копируется или нарезка не завершена.')
        if not stop.is_set():progress(1, 'Нарезка завершена', 0, 0)
        queue['status']='stopped' if stop.is_set() else 'errors' if queue['errors'] else 'completed'
        quality.save_queue(ROOT,queue)
        print('Нарезка завершена. Части находятся в input.', flush=True)
        return
    if not stop.is_set():
        banners = [p for p in (ROOT / 'banner').iterdir() if p.is_file() and p.suffix.lower() in IMAGE | VIDEO]
        if len(banners) == 1:
            banner = banners[0]
            videos = sorted((p for p in (ROOT / 'input').iterdir() if p.is_file() and (p.suffix.lower() in VIDEO or segments.is_segment(p))),key=lambda p:p.name.casefold())
            if options.get('only_names'):videos=[p for p in videos if p.name in options['only_names']]
            for index, video in enumerate(videos):
                progress(index / max(1, len(videos)), video.name, index, len(videos))
                if stop.is_set():
                    break
                if video.suffix.lower() not in VIDEO and not segments.is_segment(video):
                    continue
                from captions import edit_signature
                try:
                    stamp = (video.stat().st_size, video.stat().st_mtime_ns,
                             banner.stat().st_size, banner.stat().st_mtime_ns, banner.name, 'captions-v12-fixed-ad-freeze'+('-smooth-cached-games-v4' if options.get('gameplay') else ''), ranges.get(video), text_color, outline_color, json.dumps({k:v for k,v in options.items() if k!='only_names'}, sort_keys=True), edit_signature(video) if options.get('subtitles_enabled',True) else '')
                    expected=info(video)[0]+(info(banner,False)[0] if banner.suffix.lower() in VIDEO else 5)
                except (OSError,ValueError,KeyError,TypeError) as error:
                    queue['errors'].append(video.name+': '+str(error));quality.save_queue(ROOT,queue);print(error,flush=True);continue
                key = hashlib.sha256(repr(stamp).encode()).hexdigest()
                output = result_path(video.name)
                if not options.get('only_names') and state.get(video.name) == key and output.is_file() and output.stat().st_size>0:
                    try:
                        quality.validate(output,expected,stop)
                        if not stamp[6] and not stop.is_set():remove_processed_source(video,output,stamp,options.get('source_policy','delete'))
                        continue
                    except (OSError,ValueError):
                        if stop.is_set():break
                        print('Пересоздаю повреждённый результат: '+video.name,flush=True)
                temp = output.with_suffix('.partial.mp4')
                queue['current']=video.name
                quality.save_queue(ROOT,queue)
                print('Обработка: ' + video.name, flush=True)
                try:
                    with tempfile.TemporaryDirectory(dir=ROOT) as caption_dir:
                        captions = None
                        if options.get('subtitles_enabled',True) and info(video)[1]:
                            from captions import generate
                            captions = Path(caption_dir) / 'subtitles.ass'
                            print('Распознавание речи: ' + video.name, flush=True)
                            progress(index / max(1, len(videos)), 'Распознавание речи: ' + video.name, index, len(videos))
                            generate(video, captions, text_color, outline_color, options, stop=stop)
                        render_options=dict(options)
                        if options.get('gameplay'):
                            import gameplay
                            variant,seed=gameplay.reserve(ROOT,repr((video.name,stamp[:2])))
                            game=Path(caption_dir)/'game.mp4'
                            progress(index/max(1,len(videos)), 'Анимация: '+gameplay.NAMES[variant],index,len(videos))
                            gameplay.generate(game,info(video)[0],variant,seed,stop,lambda value:progress(index/max(1,len(videos)),f'Анимация: {gameplay.NAMES[variant]} · {value:.0%}',index,len(videos)))
                            render_options['_game_path']=str(game)
                        result = render_export(command(video, banner, temp, captions, render_options), info(video)[0] + (info(banner,False)[0] if banner.suffix.lower() in VIDEO else 5), lambda fraction: progress((index + fraction) / max(1, len(videos)), 'Рендер: ' + video.name, index, len(videos)), stop)
                except (ValueError, RuntimeError, OSError) as error:
                    temp.unlink(missing_ok=True)
                    queue['errors'].append(video.name + ': ' + str(error))
                    quality.save_queue(ROOT,queue)
                    print(error, flush=True)
                    continue
                if result.returncode:
                    queue['errors'].append(video.name + ': ' + result.stderr[-500:])
                    quality.save_queue(ROOT,queue)
                    print(result.stderr, flush=True)
                    temp.unlink(missing_ok=True)
                    continue
                try:
                    progress(index/max(1,len(videos)), 'Проверка результата: '+video.name,index,len(videos))
                    quality.validate(temp,expected,stop)
                    if stop.is_set():raise ValueError('Задача отменена')
                    if (video.stat().st_size,video.stat().st_mtime_ns)!=stamp[:2] or ranges.get(video)!=stamp[6]:raise ValueError('Исходник или выбранный отрезок изменился во время обработки')
                    if (banner.stat().st_size,banner.stat().st_mtime_ns)!=stamp[2:4]:raise ValueError('Баннер изменился во время обработки')
                except (OSError,ValueError) as error:
                    temp.unlink(missing_ok=True)
                    queue['errors'].append(video.name + ': ' + str(error))
                    quality.save_queue(ROOT,queue)
                    print(error,flush=True)
                    continue
                try:
                    temp.replace(output)
                    state[video.name] = key
                    saved = state_path.with_suffix('.tmp')
                    saved.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
                    saved.replace(state_path)
                    if not stamp[6]:remove_processed_source(video, output, stamp, options.get('source_policy', 'delete'))
                except (OSError,ValueError) as error:
                    temp.unlink(missing_ok=True);queue['errors'].append(video.name+': '+str(error));quality.save_queue(ROOT,queue);print(error,flush=True);continue
                queue['completed'].append(video.name)
                queue['current']=None
                quality.save_queue(ROOT,queue)
                print('Готово: ' + output.name, flush=True)
        else:
            queue['errors'].append('Нужен ровно один баннер в папке banner.')
        if not stop.is_set():queue['errors'].extend(cleanup_long_sources(options.get('source_policy', 'delete'),stop))
    queue['status']='stopped' if stop.is_set() else 'errors' if queue['errors'] else 'completed'
    queue['current']=None
    quality.save_queue(ROOT,queue)
    if not stop.is_set():progress(1, 'Очередь завершена', len(videos) if 'videos' in locals() else 0, len(videos) if 'videos' in locals() else 0)
    print('Очередь завершена. Для новых видео нажмите «Начать обработку».', flush=True)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
