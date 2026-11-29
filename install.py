"""Create an isolated environment and a platform launcher; no administrator rights required."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    if not (3, 11) <= sys.version_info[:2] <= (3, 14):
        raise SystemExit('Install Python 3.11–3.14 with Tkinter first: https://www.python.org/downloads/')
    try:
        import tkinter
    except ImportError:
        raise SystemExit('Tkinter missing. Ubuntu/Debian: sudo apt install python3-tk python3-venv. macOS: install Python from python.org.')
    environment = ROOT / '.venv'
    python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        subprocess.run([sys.executable, '-m', 'venv', str(environment)], check=True)
    subprocess.run([str(python), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')], check=True)
    if os.name == 'nt':
        script = ROOT / 'Запустить.cmd'
        print('Ready. Open: ' + str(script))
    else:
        import shlex
        launcher = ROOT / 'BannerCut.command'
        launcher.write_text('#!/bin/sh\ncd ' + shlex.quote(str(ROOT)) + '\nexec ' + shlex.quote(str(python)) + ' ' + shlex.quote(str(ROOT / 'gui.py')) + '\n')
        launcher.chmod(0o755)
        if sys.platform.startswith('linux'):
            desktop = Path.home() / '.local/share/applications/bannercut.desktop'
            desktop.parent.mkdir(parents=True, exist_ok=True)
            executable = str(python).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
            app = str(ROOT / 'gui.py').replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
            desktop.write_text('[Desktop Entry]\nType=Application\nName=BannerCut\nExec="' + executable + '" "' + app + '"\nTerminal=false\nCategories=AudioVideo;Video;\n')
        print('Ready. Open: ' + str(launcher))


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit('Installation failed; see output above. Exit code: ' + str(error.returncode))
