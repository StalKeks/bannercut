import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
        '--windowed', '--name', 'BannerCut',
        '--collect-all', 'customtkinter', '--collect-all', 'tkinterdnd2',
        '--collect-all', 'faster_whisper', '--collect-all', 'ctranslate2',
        '--collect-all', 'imageio_ffmpeg', '--collect-all', 'onnxruntime',
        '--copy-metadata', 'faster-whisper',
        '--add-data', 'theme.json:.', '--add-data', 'GUIDE.txt:.',
        '--add-data', 'complete.wav:.', '--add-data', 'toast.ps1:.',
        '--add-data', 'LICENSE:.', 'gui.py']
subprocess.run(args, cwd=root, check=True)
