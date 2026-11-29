from pathlib import Path
from platform_utils import ROOT

_model = None


def timestamp(t):
    n = max(0, round(t * 100))
    return f'{n//360000}:{n//6000%60:02d}:{n//100%60:02d}.{n%100:02d}'


def ass_color(color):
    import re
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        raise ValueError('Некорректный цвет субтитров')
    return color[5:7] + color[3:5] + color[1:3]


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
Style: Default,Arial,68,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,70,70,290,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    header = header.replace('&H00FFFFFF', '&H00' + base).replace('&H00000000', '&H00' + outline)
    font = str(options.get('font', 'Arial')).replace(',', '').replace('\n', '')
    size = int(options.get('font_size', 68))
    margin = int(options.get('subtitle_margin', 290))
    header = header.replace('Default,Arial,68,', f'Default,{font},{size},').replace(',290,1', f',{margin},1')
    highlight = ass_color(options.get('highlight_color', '#FFFF00'))
    lines = [header]
    for offset in range(0, len(words), 3):
        group = words[offset:offset+3]
        for i, (start, end, _) in enumerate(group):
            if end <= start:
                continue
            text = ' '.join(('{\\c&H' + highlight + '&}' if j == i else '{\\c&H' + base + '&}') +
                            word.replace('\\', '').replace('{', '').replace('}', '').replace('\n', ' ').upper()
                            for j, (_, _, word) in enumerate(group))
            lines.append(f'Dialogue: 0,{timestamp(start)},{timestamp(end)},Default,,0,0,0,,{text}\n')
    Path(path).write_text(''.join(lines), encoding='utf-8-sig')


def generate(video, path, text_color='#FFFFFF', outline_color='#000000', options=None):
    options = options or {}
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        print('Загрузка модели субтитров (при первом запуске нужен интернет)...', flush=True)
        _model = WhisperModel('small', device='cpu', compute_type='int8',
                              download_root=str(ROOT / 'models'))
    segments, _ = _model.transcribe(str(video), word_timestamps=True, vad_filter=True)
    words = [(w.start, w.end, w.word.strip()) for segment in segments for w in (segment.words or []) if w.word.strip()]
    write_ass(words, path, text_color, outline_color, options)
