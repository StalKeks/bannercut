import subprocess
import tempfile
from pathlib import Path
import tkinter
import customtkinter
import faster_whisper
import tkinterdnd2
import bot
import captions

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    ffmpeg = bot.imageio_ffmpeg.get_ffmpeg_exe()
    for name, size in [('source', '160x240'), ('banner', '120x40')]:
        subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i',
                        f'color=blue:s={size}:d=1', '-y', str(root / (name + '.mp4'))], check=True)
    captions.write_ass([(0, .5, 'Test'), (.5, 1, 'captions')], root / 'test.ass')
    result = subprocess.run(bot.command(root / 'source.mp4', root / 'banner.mp4', root / 'out.mp4', root / 'test.ass'), capture_output=True)
    assert result.returncode == 0, result.stderr.decode('utf-8', errors='replace')
    assert abs(bot.info(root / 'out.mp4')[0] - 2) < .2
    import quality
    quality.validate(root / 'out.mp4',2)
    assert quality.boundaries(root / 'source.mp4',13,5,False)==[0,5,10,13]
print('PASS imports, FFmpeg, subtitle rendering and advertisement')
