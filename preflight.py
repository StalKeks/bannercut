import math
import queue
import threading
from pathlib import Path
import customtkinter as ctk
from ui import Button,FONT
import bot


def show(app,proceed):
    if getattr(app,'preflight_window',None) is not None and app.preflight_window.winfo_exists():
        app.preflight_window.lift();return
    window=ctk.CTkToplevel(app.root);app.preflight_window=window;window.title('Перед экспортом');window.geometry('540x400');window.transient(app.root);window.grab_set()
    ctk.CTkLabel(window,text='Проверим перед запуском',font=(FONT,22,'bold')).pack(pady=20)
    text=ctk.CTkLabel(window,text='Считаю части и длительность…',justify='left',wraplength=480);text.pack(fill='both',expand=True,padx=28)
    result=queue.Queue();cancel=threading.Event();app.tool_stop=cancel
    def close():
        cancel.set();app.once_names=None;window.destroy()
    window.protocol('WM_DELETE_WINDOW',close)
    mode=app.mode_names[app.mode.get()];seconds=int(app.length.get());project=app.project_name()
    if getattr(app,'once_names',None):mode='banner'
    def work():
        try:
            count=0;duration=0
            sources=[]
            if mode!='banner':sources += [(p,True) for p in (bot.ROOT/'long_input').iterdir() if p.suffix.lower() in bot.VIDEO]
            if mode!='split':sources += [(p,False) for p in (bot.ROOT/'input').iterdir() if p.suffix.lower() in bot.VIDEO or bot.segments.is_segment(p)]
            if mode=='all':
                planned={str(p.resolve()) for p,is_long in sources if is_long}
                sources=[(p,is_long) for p,is_long in sources if is_long or not bot.segments.is_segment(p) or str(Path(bot.segments.read(p)['source']).resolve()) not in planned]
            if getattr(app,'once_names',None):sources=[(p,False) for p in (bot.ROOT/'input').iterdir() if p.name in app.once_names]
            for path,split in sources:
                if cancel.is_set():return
                length=bot.info(path)[0];count+=math.ceil(length/seconds) if split else 1;duration+=length
            ads=[p for p in (bot.ROOT/'banner').iterdir() if p.suffix.lower() in bot.VIDEO|bot.IMAGE]
            ad=(bot.info(ads[0],False)[0] if ads[0].suffix.lower() in bot.VIDEO else 5) if len(ads)==1 and mode!='split' else 0
            total=duration+ad*count
            policy={'delete':'Удалить после успешной проверки','archive':'Перенести в архив','keep':'Сохранить'}.get(app.options.get('source_policy','delete'))
            if any(bot.ranges.get(p) for p,_ in sources):policy+='; полные исходники выбранных отрезков сохраняются'
            result.put((f'Проект: {project}\nВидео в папках: {len(sources)}\nЧастей: около {count}\nОбщая длительность: около {int(total)//60} мин {int(total)%60} с\n\nИсходники: {policy}\nСубтитры: '+('включены' if app.options.get('subtitles_enabled',True) else 'выключены')+('\nИгра снизу: 30 вариантов, без повторов в наборе' if app.options.get('gameplay') and mode!='split' else '')+'\n\nОценка до учёта пауз и уже готовых частей.',None))
        except Exception as error:result.put((None,str(error)))
    worker=threading.Thread(target=work,daemon=True);app.tool_worker=worker;worker.start()
    button=Button(window,text='Начать экспорт',state='disabled');button.pack(fill='x',padx=24,pady=20)
    def begin():
        window.destroy();proceed()
    button.configure(command=begin)
    def poll():
        if not window.winfo_exists():return
        if worker.is_alive() or result.empty():window.after(100,poll);return
        message,error=result.get();text.configure(text=error or message)
        if not error:button.configure(state='normal')
    poll()
