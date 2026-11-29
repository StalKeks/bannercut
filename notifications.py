import os
import subprocess
import sys
import threading
from platform_utils import RESOURCE


def ready(app, message):
    options=dict(app.options)
    def deliver():
        if options.get('completion_popup',True):
            try:
                if sys.platform=='win32':
                    environment=dict(os.environ,BANNERCUT_NOTICE=message)
                    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(RESOURCE/'toast.ps1')],env=environment,capture_output=True,encoding='utf-8',errors='replace',creationflags=subprocess.CREATE_NO_WINDOW,timeout=20)
                    if result.returncode:app.write('Уведомление не доставлено: '+result.stderr[-300:])
                elif sys.platform=='darwin':
                    subprocess.run(['osascript','-e','on run argv','-e','display notification (item 1 of argv) with title "BannerCut"','-e','end run',message],capture_output=True,timeout=10)
                else:
                    subprocess.run(['notify-send','--app-name=BannerCut','BannerCut',message],capture_output=True,timeout=10)
            except (OSError,subprocess.TimeoutExpired) as error:app.write('Уведомление не доставлено: '+str(error))
        if options.get('completion_sound',True):
            try:
                if sys.platform=='win32':
                    import winsound
                    winsound.PlaySound(str(RESOURCE/'complete.wav'),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
                elif sys.platform=='darwin':subprocess.Popen(['afplay',str(RESOURCE/'complete.wav')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                else:subprocess.Popen(['paplay',str(RESOURCE/'complete.wav')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except (OSError,RuntimeError):pass
    threading.Thread(target=deliver,daemon=True).start()
