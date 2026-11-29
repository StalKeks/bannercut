import os
import subprocess
import sys
from pathlib import Path

RESOURCE = Path(__file__).resolve().parent
if getattr(sys, 'frozen', False):
    ROOT = Path.home() / 'BannerCut'
else:
    ROOT = RESOURCE
ROOT.mkdir(parents=True, exist_ok=True)


def open_path(path):
    path = str(Path(path).resolve())
    if sys.platform == 'win32':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path])
