import hashlib
import json
import math
import tempfile
import re
import subprocess
import time
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
VIDEO = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v'}
IMAGE = {'.png', '.jpg', '.jpeg', '.webp'}


def info(path):
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-i', str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    match = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
    if not match:
        raise ValueError('Cannot read duration: ' + str(path))
    h, m, sec = map(float, match.groups())
    return h * 3600 + m * 60 + sec, 'Audio:' in r.stderr


def command(video, banner, output, captions=None):
    duration, has_audio = info(video)
    ad_duration, ad_audio = info(banner) if banner.suffix.lower() in VIDEO else (5, False)
    mid = duration / 2
    source = '0:v'
    prefix = []
    if captions is not None:
        escaped = str(captions).replace('\\', '/').replace(':', r'\:').replace("'", r"\'")
        prefix = [f"[0:v]ass=filename='{escaped}'[captioned]"]
        source = 'captioned'
    filters = prefix + [
        f'[{source}]split=2[first][last]',
        '[0:v]null[still]',
        f'[first]trim=end={mid},setpts=PTS-STARTPTS,fps=30,setsar=1[v0]',
        f'[still]trim=start={mid},setpts=PTS-STARTPTS,trim=end_frame=1,'
        f'tpad=stop_mode=clone:stop_duration={ad_duration},trim=duration={ad_duration},fps=30,setsar=1[bg]',
        f'[last]trim=start={mid},setpts=PTS-STARTPTS,fps=30,setsar=1[v2]',
        '[1:v]setpts=PTS-STARTPTS[ad]',
        '[ad][bg]scale2ref=w=main_w*0.6:h=ow/mdar[small][background]',
        f'[background][small]overlay=(W-w)/2:(H-h)/2:eof_action=repeat,trim=duration={ad_duration},setsar=1[v1]',
    ]
    if has_audio:
        filters += [f'[0:a]asplit[a0][a2]',
                    f'[a0]atrim=end={mid},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[pre]',
                    f'[a2]atrim=start={mid},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[post]']
    else:
        filters += [f'anullsrc=r=48000:cl=stereo,atrim=duration={mid}[pre]',
                    f'anullsrc=r=48000:cl=stereo,atrim=duration={duration-mid}[post]']
    filters += ([f'[1:a]atrim=duration={ad_duration},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[advert]']
                if ad_audio else [f'anullsrc=r=48000:cl=stereo,atrim=duration={ad_duration}[advert]'])
    filters += ['[v0][pre][v1][advert][v2][post]concat=n=3:v=1:a=1[out][audio]']
    loop = ['-loop', '1'] if banner.suffix.lower() in IMAGE else []
    return [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
            '-nostdin', '-y', '-i', str(video), *loop, '-i', str(banner),
            '-filter_complex', ';'.join(filters), '-map', '[out]', '-map', '[audio]',
            '-c:v', 'libx264', '-crf', '20', '-preset', 'fast', '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-movflags', '+faststart', str(output)]


def remove_processed_source(video, output, stamp):
    if not output.is_file() or output.stat().st_size == 0:
        return False
    if (video.stat().st_size, video.stat().st_mtime_ns) != stamp[:2]:
        return False
    try:
        video.unlink()
    except OSError as error:
        print('Не удалось удалить исходник: ' + str(error), flush=True)
        return False
    return True


def split_long_videos(observed, clip_seconds=60):
    state_path = ROOT / 'split_processed.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    for video in (ROOT / 'long_input').iterdir():
        if not video.is_file() or video.suffix.lower() not in VIDEO:
            continue
        stamp = (video.stat().st_size, video.stat().st_mtime_ns)
        key = hashlib.sha256(repr((video.name, stamp, clip_seconds)).encode()).hexdigest()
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
                   ((ROOT / 'output' / (part + '.mp4')).is_file() and
                    (ROOT / 'output' / (part + '.mp4')).stat().st_size > 0)
                   for part in entry['parts']):
                continue
            print('Восстановление отсутствующих частей: ' + video.name, flush=True)
        if observed.get(video.name) != stamp:
            observed[video.name] = stamp
            continue
        print('Нарезка: ' + video.name, flush=True)
        try:
            duration, _ = info(video)
            # Stage all parts before exposing them to the banner processor.
            with tempfile.TemporaryDirectory(dir=ROOT) as directory:
                staged = []
                for index in range(math.ceil(duration / clip_seconds)):
                    part = Path(directory) / f'{video.stem}_{key[:8]}_part{index+1:03d}.mp4'
                    args = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
                            '-nostdin', '-y', '-ss', str(index * clip_seconds), '-i', str(video),
                            '-t', str(min(clip_seconds, duration-index*clip_seconds)), '-map', '0:v:0', '-map', '0:a?',
                            '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
                            '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(part)]
                    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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
                state[video.name] = {'key': key, 'stamp': list(stamp), 'parts': [p.name for p in staged]}
                saved = state_path.with_suffix('.tmp')
                saved.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
                saved.replace(state_path)
                print(f'Нарезано частей: {len(staged)}', flush=True)
        except (ValueError, OSError) as error:
            print('Ошибка нарезки: ' + str(error), flush=True)


def cleanup_long_sources():
    path = ROOT / 'split_processed.json'
    if not path.exists():
        return
    state = json.loads(path.read_text(encoding='utf-8'))
    processed_path = ROOT / 'processed.json'
    processed = json.loads(processed_path.read_text(encoding='utf-8')) if processed_path.exists() else {}
    for name, entry in state.items():
        if not isinstance(entry, dict) or not entry.get('parts'):
            continue
        source = ROOT / 'long_input' / name
        if not source.is_file():
            continue
        if [source.stat().st_size, source.stat().st_mtime_ns] != entry['stamp']:
            continue
        if all(part in processed and (ROOT / 'output' / (part + '.mp4')).is_file()
               and (ROOT / 'output' / (part + '.mp4')).stat().st_size > 0 for part in entry['parts']):
            try:
                source.unlink()
                print('Удалён длинный исходник: ' + name, flush=True)
            except OSError as error:
                print('Не удалось удалить длинный исходник: ' + str(error), flush=True)


def main(stop=None, clip_seconds=60, mode="all", text_color="#FFFFFF", outline_color="#000000"):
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
    observed = {}
    long_observed = {}
    print('Бот запущен. Видео: input; один баннер: banner; результат: output. Ctrl+C — выход.', flush=True)
    if mode in ('all', 'split'):
        split_long_videos(long_observed, clip_seconds)
        if stop.wait(2):
            return
        split_long_videos(long_observed, clip_seconds)
    if mode == 'split':
        print('Нарезка завершена. Части находятся в input.', flush=True)
        return
    if not stop.is_set():
        banners = [p for p in (ROOT / 'banner').iterdir() if p.suffix.lower() in IMAGE | VIDEO]
        if len(banners) == 1:
            banner = banners[0]
            for video in (ROOT / 'input').iterdir():
                if stop.is_set():
                    break
                if video.suffix.lower() not in VIDEO:
                    continue
                stamp = (video.stat().st_size, video.stat().st_mtime_ns,
                         banner.stat().st_size, banner.stat().st_mtime_ns, banner.name, 'captions-v7', text_color, outline_color)
                key = hashlib.sha256(repr(stamp).encode()).hexdigest()
                if state.get(video.name) == key:
                    continue
                output = ROOT / 'output' / (video.name + '.mp4')
                temp = output.with_suffix('.partial.mp4')
                print('Обработка: ' + video.name, flush=True)
                try:
                    with tempfile.TemporaryDirectory(dir=ROOT) as caption_dir:
                        captions = None
                        if info(video)[1]:
                            from captions import generate
                            captions = Path(caption_dir) / 'subtitles.ass'
                            print('Распознавание речи: ' + video.name, flush=True)
                            generate(video, captions, text_color, outline_color)
                        result = subprocess.run(command(video, banner, temp, captions), capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except (ValueError, RuntimeError, OSError) as error:
                    print(error, flush=True)
                    continue
                if result.returncode:
                    print(result.stderr, flush=True)
                    temp.unlink(missing_ok=True)
                    continue
                if (video.stat().st_size, video.stat().st_mtime_ns) != stamp[:2]:
                    temp.unlink(missing_ok=True)
                    continue
                temp.replace(output)
                state[video.name] = key
                saved = state_path.with_suffix('.tmp')
                saved.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
                saved.replace(state_path)
                remove_processed_source(video, output, stamp)
                print('Готово: ' + output.name, flush=True)
        cleanup_long_sources()
    print('Очередь завершена. Для новых видео нажмите «Начать обработку».', flush=True)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
