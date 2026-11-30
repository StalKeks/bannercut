import os
import subprocess
import sys
from pathlib import Path
from contextlib import contextmanager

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
except (OSError,ValueError,KeyError,TypeError):pass
ROOT.mkdir(parents=True, exist_ok=True)


@contextmanager
def processing_lock(root,name='.processing.lock'):
    path=Path(root)/name;path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        if path.stat().st_size==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        try:
            if sys.platform=='win32':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as error:raise ValueError('Этот проект занят другой задачей или другим окном BannerCut.') from error
        try:yield
        finally:
            handle.seek(0)
            if sys.platform=='win32':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


def open_path(path):
    path = str(Path(path).resolve())
    if sys.platform == 'win32':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path])
