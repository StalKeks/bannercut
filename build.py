import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
        '--windowed', '--name', 'BannerCut',
        '--icon', 'assets/BannerCut.icns' if sys.platform=='darwin' else 'assets/BannerCut.ico' if sys.platform=='win32' else 'assets/BannerCut.png',
        '--add-data', 'assets:assets',
        '--hidden-import', 'PIL.ImageTk', '--hidden-import', 'PIL._tkinter_finder',
        '--collect-all', 'yt_dlp', '--collect-all', 'yt_dlp_ejs', '--collect-all', 'ffpyplayer', '--collect-all', 'customtkinter', '--collect-all', 'tkinterdnd2',
        '--collect-all', 'faster_whisper', '--collect-all', 'ctranslate2',
        '--collect-all', 'imageio_ffmpeg', '--collect-all', 'onnxruntime',
        '--copy-metadata', 'faster-whisper', '--copy-metadata', 'ffpyplayer',
        '--add-data', 'THIRD_PARTY.txt:.',
        '--add-data', 'theme.json:.', '--add-data', 'GUIDE.txt:.',
        '--add-data', 'complete.wav:.', '--add-data', 'toast.ps1:.',
        '--add-data', 'LICENSE:.', 'gui.py']
subprocess.run(args, cwd=root, check=True)
