import json
import queue
import threading
import urllib.request
import webbrowser
import customtkinter as ctk
from ui import Button, FONT
from version import VERSION


def check(app):
    window=ctk.CTkToplevel(app.root);window.title('Обновления BannerCut');window.geometry('520x230')
    label=ctk.CTkLabel(window,text='Проверка GitHub…',wraplength=470);label.pack(padx=20,pady=30)
    results=queue.Queue()
    def work():
        try:
            request=urllib.request.Request('https://api.github.com/repos/StalKeks/bannercut/releases/latest',headers={'User-Agent':'BannerCut/'+VERSION})
            with urllib.request.urlopen(request,timeout=15) as response:data=json.load(response)
            results.put((data,None))
        except Exception as error:results.put((None,str(error)))
    threading.Thread(target=work,daemon=True).start()
    def poll():
        if not window.winfo_exists():return
        if results.empty():window.after(150,poll);return
        data,error=results.get()
        if error:label.configure(text='Не удалось проверить обновления: '+error);return
        latest=data.get('tag_name','').lstrip('v')
        def numeric(value):return tuple(int(x) for x in value.split('.'))
        try:new=numeric(latest)>numeric(VERSION)
        except ValueError:new=False
        label.configure(text=f'Установлена {VERSION}. Последний релиз: {latest}.'+(' Доступно обновление.' if new else ' Обновление не требуется.'))
        Button(window,text='Открыть загрузки',command=lambda:webbrowser.open('https://github.com/StalKeks/bannercut/releases/latest')).pack(pady=10)
    poll()
