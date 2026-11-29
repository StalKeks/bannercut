import subprocess
import sys
from pathlib import Path
import customtkinter as ctk
from platform_utils import open_path
from ui import Button


def ready(app, filename):
    if app.options.get('completion_sound',True):
        try:
            if sys.platform=='win32':
                import winsound
                winsound.MessageBeep(winsound.MB_OK)
            elif sys.platform=='darwin' and Path('/System/Library/Sounds/Glass.aiff').exists():
                subprocess.Popen(['afplay','/System/Library/Sounds/Glass.aiff'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            else:app.root.bell()
        except (OSError,RuntimeError):pass
    if not app.options.get('completion_popup',True):return
    previous=getattr(app,'completion_popup',None)
    if previous is not None and previous.winfo_exists():previous.destroy()
    popup=ctk.CTkToplevel(app.root)
    app.completion_popup=popup
    popup.withdraw()
    popup.overrideredirect(True)
    popup.attributes('-topmost',True)
    popup.configure(fg_color='#10141e')
    frame=ctk.CTkFrame(popup,corner_radius=16,fg_color='#1a2030',border_width=1,border_color='#524078')
    frame.pack(fill='both',expand=True,padx=2,pady=2)
    row=ctk.CTkFrame(frame,fg_color='transparent');row.pack(fill='x',padx=16,pady=(12,0))
    ctk.CTkLabel(row,text='✓  Видео готово',text_color='#bda6ff',font=('Segoe UI',16,'bold')).pack(side='left')
    ctk.CTkButton(row,text='×',width=28,height=26,fg_color='transparent',hover_color='#343f58',command=popup.destroy).pack(side='right')
    ctk.CTkLabel(frame,text=filename,wraplength=340,justify='left',font=('Segoe UI',11)).pack(anchor='w',padx=16,pady=8)
    Button(frame,text='Открыть результаты',command=lambda:open_path(app_output(app))).pack(anchor='e',padx=16,pady=(0,12))
    popup.update_idletasks()
    x=max(0,app.root.winfo_screenwidth()-400)
    y=max(0,app.root.winfo_screenheight()-240)
    popup.geometry(f'380x175+{x}+{y}')
    popup.deiconify()
    def dismiss():
        if popup.winfo_exists():popup.destroy()
    popup.after(7000,dismiss)


def app_output(app):
    import bot
    return bot.ROOT/'output'
