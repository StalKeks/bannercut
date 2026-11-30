import json
import subprocess
import sys
import uuid
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from ui import Button, FONT
from platform_utils import BASE_ROOT, ROOT


def manager(app):
    if app.is_busy():
        messagebox.showinfo('Проекты','Дождитесь окончания текущей задачи.');return
    if any(getattr(app,name,None) is not None and getattr(app,name).winfo_exists() for name in ('style_window','editor_window','player_window')):
        messagebox.showinfo('Проекты','Сохраните изменения и закройте настройки, плеер или редактор перед сменой проекта.');return
    window=ctk.CTkToplevel(app.root);window.title('Проекты');window.geometry('470x480')
    ctk.CTkLabel(window,text='Твои проекты',font=(FONT,24,'bold')).pack(pady=20)
    listing=ctk.CTkScrollableFrame(window);listing.pack(fill='both',expand=True,padx=20,pady=10)
    def switch(path):
        if app.is_busy():return
        try:app.save_settings()
        except (OSError,ValueError) as error:
            messagebox.showerror('Проект','Не удалось сохранить настройки: '+str(error));return
        selection=BASE_ROOT/'.active_project.json'
        if path==BASE_ROOT:selection.unlink(missing_ok=True)
        else:
            temporary=selection.with_suffix('.tmp');temporary.write_text(json.dumps({'path':str(path)}),encoding='utf-8');temporary.replace(selection)
        args=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).parent/'gui.py')]
        subprocess.Popen(args,cwd=str(BASE_ROOT))
        app.root.destroy()
    Button(listing,text='Общая студия'+(' · открыта' if ROOT==BASE_ROOT else ''),command=lambda:switch(BASE_ROOT)).pack(fill='x',pady=5)
    folder=BASE_ROOT/'projects';folder.mkdir(exist_ok=True)
    for path in folder.iterdir():
        try:name=json.loads((path/'project.json').read_text(encoding='utf-8'))['name']
        except (OSError,ValueError,KeyError,TypeError):continue
        if not isinstance(name,str):continue
        Button(listing,text=name+(' · открыт' if path==ROOT else ''),command=lambda p=path:switch(p)).pack(fill='x',pady=5)
    def create():
        name=ctk.CTkInputDialog(text='Название проекта',title='Новый проект').get_input()
        if not name or not name.strip():return
        path=folder/uuid.uuid4().hex;path.mkdir()
        (path/'project.json').write_text(json.dumps({'name':name.strip()},ensure_ascii=False),encoding='utf-8')
        switch(path)
    Button(window,text='+ Новый проект',command=create).pack(fill='x',padx=20,pady=20)
