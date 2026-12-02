import math
import queue
import threading
from pathlib import Path
import customtkinter as ctk
from ui import Button,FONT
import bot


def available_mode(root,mode):
    if mode!='banner':return mode
    short=any(p.is_file() and (p.suffix.lower() in bot.VIDEO or bot.segments.is_segment(p)) for p in (root/'input').iterdir())
    long=any(p.is_file() and p.suffix.lower() in bot.VIDEO for p in (root/'long_input').iterdir())
    return 'all' if long and not short else mode


def show(app,proceed):
    if getattr(app,'preflight_window',None) is not None and app.preflight_window.winfo_exists():
        app.preflight_window.lift();return
    window=ctk.CTkToplevel(app.root);app.preflight_window=window;window.title('Перед экспортом');window.geometry('540x520');window.transient(app.root);window.grab_set()
    ctk.CTkLabel(window,text='Проверим перед запуском',font=(FONT,22,'bold')).pack(pady=20)
    text=ctk.CTkLabel(window,text='Считаю части и длительность…',justify='left',wraplength=480);text.pack(fill='both',expand=True,padx=28)
    result=queue.Queue();cancel=threading.Event();app.tool_stop=cancel
    def close():
        cancel.set();app.once_names=None;window.destroy()
    window.protocol('WM_DELETE_WINDOW',close)
    mode=app.mode_names[app.mode.get()];seconds=int(app.length.get());project=app.project_name()
    if getattr(app,'once_names',None):mode='banner'
    once_names=tuple(getattr(app,'once_names',None) or ())
    def work():
        try:
            count=0;duration=0;warnings=[]
            sources=[]
            if mode!='banner':sources += [(p,True) for p in (bot.ROOT/'long_input').iterdir() if p.is_file() and p.suffix.lower() in bot.VIDEO]
            if mode!='split':sources += [(p,False) for p in (bot.ROOT/'input').iterdir() if p.is_file() and (p.suffix.lower() in bot.VIDEO or bot.segments.is_segment(p))]
            if mode=='all':
                planned={str(p.resolve()) for p,is_long in sources if is_long}
                filtered=[]
                for p,is_long in sources:
                    try:
                        if not is_long and bot.segments.is_segment(p) and str(Path(bot.segments.read(p)['source']).resolve()) in planned:continue
                    except (OSError,ValueError):pass
                    filtered.append((p,is_long))
                sources=filtered
            if once_names:sources=[(p,False) for p in (bot.ROOT/'input').iterdir() if p.is_file() and p.name in once_names]
            for path,split in sources:
                if cancel.is_set():return
                try:length=bot.info(path)[0]
                except (OSError,ValueError) as error:warnings.append(path.name+': '+str(error));continue
                count+=math.ceil(length/seconds) if split else 1;duration+=length
            if count==0:
                result.put((None,'Нет доступных видео для обработки. Добавьте файлы или проверьте исходники.'+('\n\n'+warnings[0] if warnings else '')));return
            ads=[p for p in (bot.ROOT/'banner').iterdir() if p.is_file() and p.suffix.lower() in bot.VIDEO|bot.IMAGE]
            ad=(bot.info(ads[0],False)[0] if ads[0].suffix.lower() in bot.VIDEO else 5) if len(ads)==1 and mode!='split' else 0
            total=duration+ad*count
            policy={'delete':'Удалить после успешной проверки','archive':'Перенести в архив','keep':'Сохранить'}.get(app.options.get('source_policy','delete'))
            for p,_ in sources:
                try:
                    if bot.ranges.get(p):policy+='; полные исходники выбранных отрезков сохраняются';break
                except (OSError,ValueError):pass
            result.put((f'Проект: {project}\nВидео в папках: {len(sources)}\nЧастей: около {count}\nОбщая длительность: около {int(total)//60} мин {int(total)%60} с\n\nИсходники: {policy}\nСубтитры: '+('включены' if app.options.get('subtitles_enabled',True) else 'выключены')+('\nИгра снизу: 30 вариантов, без повторов в наборе' if app.options.get('gameplay') and mode!='split' else '')+'\n\nОценка до учёта пауз и уже готовых частей.'+('\nНе прочитано файлов: '+str(len(warnings))+'. Ошибки будут показаны в очереди.' if warnings else ''),None))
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
