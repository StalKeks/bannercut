import os
import subprocess
import sys
from pathlib import Path

RESOURCE = Path(__file__).resolve().parent
if getattr(sys, 'frozen', False):
    ROOT = Path.home() / 'BannerCut'
else:
    ROOT = RESOURCE
BASE_ROOT=ROOT
import json
selection=BASE_ROOT/'.active_project.json'
try:
    chosen=Path(json.loads(selection.read_text(encoding='utf-8'))['path']).resolve()
    if chosen.is_relative_to((BASE_ROOT/'projects').resolve()) and (chosen/'project.json').is_file():ROOT=chosen
except (OSError,ValueError,KeyError):pass
ROOT.mkdir(parents=True, exist_ok=True)


def open_path(path):
    path = str(Path(path).resolve())
    if sys.platform == 'win32':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path])
