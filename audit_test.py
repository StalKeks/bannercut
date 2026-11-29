"""Regression checks for cancellation and truthful queue results; temporary media only."""
import json
import sys
if sys.stdout is not None and hasattr(sys.stdout,'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
import subprocess
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
import bot
import quality

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    with patch.object(bot,'ROOT',root):
        for folder in ('input','output','banner','long_input'):(root/folder).mkdir()
        bot.main(options={'subtitles_enabled':False})
        assert json.loads((root/'queue.json').read_text(encoding='utf-8'))['status']=='errors'
        stop=threading.Event();stop.set()
        bot.main(stop,mode='split')
        assert json.loads((root/'queue.json').read_text(encoding='utf-8'))['status']=='stopped'
        ffmpeg=bot.imageio_ffmpeg.get_ffmpeg_exe()
        for path in (root/'input/source.mp4',root/'banner/ad.mp4'):
            subprocess.run([ffmpeg,'-v','error','-y','-f','lavfi','-i','color=s=160x240:d=1',str(path)],check=True)
        validate=quality.validate
        stop.clear()
        def stop_after_check(*args,**kwargs):
            validate(*args,**kwargs)
            stop.set()
        with patch.object(quality,'validate',side_effect=stop_after_check):
            bot.main(stop,options={'subtitles_enabled':False,'source_policy':'delete'})
        assert (root/'input/source.mp4').exists()
        assert not list((root/'output').iterdir())
        assert json.loads((root/'queue.json').read_text(encoding='utf-8'))['status']=='stopped'

print('PASS missing-banner error, stopped split state, cancellation retains original and discards partial output')
