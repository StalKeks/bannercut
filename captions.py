from pathlib import Path
import json
import hashlib
import threading
import tempfile
import subprocess
import segments
import ranges
import math
from platform_utils import ROOT, BASE_ROOT,processing_lock

_model = None
_model_lock = threading.Lock()


def timestamp(t):
    n = max(0, round(t * 100))
    return f'{n//360000}:{n//6000%60:02d}:{n//100%60:02d}.{n%100:02d}'


def ass_color(color):
    import re
    if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        raise ValueError('Некорректный цвет субтитров')
    return color[5:7] + color[3:5] + color[1:3]


def filter_path(path):
    return str(path).replace('\\','/').replace(':',r'\:').replace("'",r"'\\\''")


def write_ass(words, path, text_color='#FFFFFF', outline_color='#000000', options=None):
    options = options or {}
    base = ass_color(text_color)
    outline = ass_color(outline_color)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00{base},&H00{base},&H00{outline},&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,70,70,{margin},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    font = str(options.get('font', 'Arial')).replace(',', '').replace('\n', '')
    size = int(options.get('font_size', 68))
    margin = int(options.get('subtitle_margin', 290))
    if options.get('gameplay'):margin+=960
    header = header.format(font=font, size=size, base=base, outline=outline, margin=margin)
    highlight = ass_color(options.get('highlight_color', '#FFFF00'))
    lines = [header]
    for offset in range(0, len(words), 3):
        group = words[offset:offset+3]
        for i, (start, end, _) in enumerate(group):
            if end <= start:
                continue
            text = ' '.join(('{\\c&H' + highlight + '&}' if j == i else '{\\c&H' + base + '&}') +
                            word.replace('\\', '').replace('{', '').replace('}', '').replace('\n', ' ').replace('\r',' ').upper()
                            for j, (_, _, word) in enumerate(group))
            lines.append(f'Dialogue: 0,{timestamp(start)},{timestamp(end)},Default,,0,0,0,,{text}\n')
    Path(path).write_text(''.join(lines), encoding='utf-8-sig')


def transcript_path(video):
    video=Path(video)
    signature=(str(video.resolve()),video.stat().st_size,video.stat().st_mtime_ns)
    selected=ranges.get(video)
    if selected:signature+=(selected,)
    directory=ROOT/'transcripts'
    directory.mkdir(exist_ok=True)
    return directory/(hashlib.sha256(repr(signature).encode()).hexdigest()+'.json')


def load_transcript(path):
    try:
        data=json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data,dict) or not isinstance(data.get('words'),list):raise ValueError()
        for word in data['words']:
            if not isinstance(word,(list,tuple)) or len(word)!=3 or not isinstance(word[2],str):raise ValueError()
            start,end=word[:2]
            if not all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (start,end)) or not 0<=start<=end:raise ValueError()
        return data
    except (ValueError,TypeError,KeyError) as error:raise ValueError('Повреждён файл субтитров: '+Path(path).name) from error


def edit_signature(video):
    path=transcript_path(video)
    if not path.exists():return ''
    data=load_transcript(path)
    return hashlib.sha256(json.dumps(data['words'],ensure_ascii=False).encode()).hexdigest() if data.get('edited') else ''


def transcribe_words(video, stop=None):
    global _model
    path=transcript_path(video)
    with _model_lock:
        if path.exists():return load_transcript(path)['words']
        if stop is not None and stop.is_set():raise ValueError('Распознавание отменено')
        from bot import info
        if not info(video)[1]:return []
        if _model is None:
            from faster_whisper import WhisperModel
            print('Загрузка модели субтитров...',flush=True)
            _model=WhisperModel('small',device='cpu',compute_type='int8',download_root=str(BASE_ROOT/'models'))
        with tempfile.TemporaryDirectory() as directory:
            audio=str(video)
            if segments.is_segment(video) or ranges.get(video):
                from bot import imageio_ffmpeg
                audio=str(Path(directory)/'audio.wav')
                from bot import render
                result=render([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error',*segments.input_args(video),'-vn','-ac','1','-ar','16000',audio],info(video)[0],lambda value:None,stop)
                if result.returncode:raise ValueError(result.stderr)
            recognized,_=_model.transcribe(audio,word_timestamps=True,vad_filter=True)
            words=[]
            for segment in recognized:
                if stop is not None and stop.is_set():raise ValueError('Распознавание отменено')
                words.extend((w.start,w.end,w.word.strip()) for w in (segment.words or []) if w.word.strip())
        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps({'words':words,'edited':False},ensure_ascii=False),encoding='utf-8');temporary.replace(path)
        return words


def save_edits(video, text):
    with processing_lock(ROOT):return _save_edits(video,text)


def _save_edits(video, text):
    from bot import info
    duration=info(video)[0]
    words=[]
    for line in text.splitlines():
        if not line.strip():continue
        start,end,word=line.split(maxsplit=2)
        start,end=float(start),float(end)
        if not 0<=start<end<=duration+.1 or words and start<words[-1][0]:
            raise ValueError('Таймкоды должны идти по порядку и попадать в длительность видео')
        words.append([start,end,word.strip()])
    path=transcript_path(video)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'words':words,'edited':True},ensure_ascii=False),encoding='utf-8')
    temporary.replace(path)


def generate(video, path, text_color='#FFFFFF', outline_color='#000000', options=None, stop=None):
    write_ass(transcribe_words(video,stop),path,text_color,outline_color,options)
