import json
import shutil
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk
from ui import Button, NumberSlider, FONT
import bot

DEFAULTS = dict(banner_size=60, banner_time=50, banner_position='center', format='original',
                font='Arial', font_size=68, subtitle_margin=290, highlight_color='#FFFF00', source_policy='delete', smart_cut=True, normalize_audio=True, completion_sound=True, completion_popup=True, subtitles_enabled=True,gameplay=False,encoder='auto')


def settings_window(app):
    if getattr(app,'style_window',None) is not None and app.style_window.winfo_exists():
        app.style_window.lift();return
    if app.is_busy():
        messagebox.showinfo("Настройки", "Дождитесь окончания обработки."); return
    window = ctk.CTkToplevel(app.root)
    app.style_window=window
    window.title('Оформление и пресеты')
    window.geometry('1080x780')
    window.minsize(980,700)
    window.configure(fg_color='#0e1014')
    content=ctk.CTkFrame(window,fg_color='transparent')
    window.grid_columnconfigure(0, weight=1)
    window.grid_rowconfigure(0, weight=1)
    content.grid(row=0, column=0, sticky='nsew')
    window.transient(app.root)
    body = ctk.CTkScrollableFrame(content, width=410, corner_radius=16, fg_color='#191d25')
    body.pack(side='left', fill='both', padx=20, pady=20)
    fields = {}
    placement={key:app.options[key] for key in ('banner_x','banner_y') if key in app.options}
    sections={name:ctk.CTkFrame(body,fg_color='transparent') for name in ('Видео','Субтитры','Поведение')}
    def section(name):
        for frame in sections.values():frame.pack_forget()
        sections[name].pack(fill='x',pady=(8,12),before=preset_bar)
    selector=ctk.CTkSegmentedButton(body,values=list(sections),command=section,height=36)
    selector.pack(fill='x',padx=10,pady=(8,14))
    preset_bar=ctk.CTkFrame(body,fg_color='transparent')
    preset_bar.pack(fill='x',side='bottom')
    choices = {
        'gameplay': {'Выключена':False,'30 игр · чередовать':True},
        'encoder': {'Авто · видеокарта / процессор':'auto','Только процессор':'cpu'},
        'subtitles_enabled': {'Добавлять субтитры':True,'Без субтитров':False},
        'completion_sound': {'Включён':True,'Выключен':False},
        'completion_popup': {'Показывать':True,'Не показывать':False},
        'smart_cut': {'По паузам':True,'Строго по времени':False},
        'normalize_audio': {'Выравнивать до −16 LUFS':True,'Не менять громкость':False},
        'banner_position': {'По центру':'center','Сверху':'top','Снизу':'bottom','На кадре':'custom'},
        'format': {'Исходный':'original','9:16 · обрезка':'crop','9:16 · размытый фон':'blur'},
        'source_policy': {'Сохранять':'keep','В архив':'archive','Удалять':'delete'},
        'font': {x:x for x in ('Arial','Segoe UI','Impact','Verdana')},
    }
    labels = {'gameplay':'Игра в нижней половине', 'encoder':'Ускорение экспорта','subtitles_enabled':'Субтитры в готовом видео', 'completion_sound':'Звук готовности', 'completion_popup':'Уведомление справа снизу', 'smart_cut':'Нарезка фраз', 'normalize_audio':'Громкость', 'banner_size':'Ширина баннера, % (10–100)', 'banner_time':'Вставка на % ролика (1–99)',
              'banner_position':'Положение баннера','format':'Формат видео','font':'Шрифт субтитров',
              'font_size':'Размер шрифта (24–120)','subtitle_margin':'Отступ снизу (30–700)',
              'highlight_color':'Цвет текущего слова · HEX','source_policy':'Исходники после обработки'}
    ranges = {'banner_size':(10,100), 'banner_time':(1,99), 'font_size':(24,120), 'subtitle_margin':(30,700)}
    for key, label in labels.items():
        category='Видео' if key in ('banner_size','banner_time','banner_position','format','gameplay','encoder') else 'Субтитры' if key in ('font','font_size','subtitle_margin','highlight_color','subtitles_enabled') else 'Поведение'
        parent=sections[category]
        ctk.CTkLabel(parent, text=label).pack(anchor='w', padx=10, pady=(12,4))
        if key in choices:
            mapping=choices[key]
            value=next((k for k,v in mapping.items() if v==app.options[key]), next(iter(mapping)))
            field=ctk.CTkOptionMenu(parent, values=list(mapping))
            field.set(value)
        elif key in ranges:
            field=NumberSlider(parent,*ranges[key],app.options[key])
        else:
            field=ctk.CTkEntry(parent, height=36)
            field.insert(0,str(app.options[key]))
        field.pack(fill='x', padx=10)
        fields[key]=field

    import gameplay
    Button(sections['Видео'],text='Посмотреть все 30 анимаций',command=lambda:gameplay.catalog(app)).pack(fill='x',padx=10,pady=(18,8))
    import subtitle_editor
    Button(sections['Субтитры'],text='Исправить текст субтитров',command=lambda:subtitle_editor.open_editor(app)).pack(fill='x',padx=10,pady=(18,8))
    color_row=ctk.CTkFrame(sections['Субтитры'],fg_color='transparent')
    color_row.pack(fill='x',padx=10,pady=(16,8))
    for key,label in [('text_color','Цвет текста'),('outline_color','Цвет обводки')]:
        Button(color_row,text=label,height=34,command=lambda k=key:app.choose_color(k)).pack(side='left',fill='x',expand=True,padx=(0,6))

    def collect():
        import re
        values={key:choices[key][field.get()] if key in choices else field.get() for key,field in fields.items()}
        values={**app.options,**values}
        values.pop('banner_x',None);values.pop('banner_y',None)
        values.update(placement)
        if values['banner_position']!='custom':
            values.pop('banner_x',None);values.pop('banner_y',None)
        for key, lo, hi in [('banner_size',10,100),('banner_time',1,99),('font_size',24,120),('subtitle_margin',30,700)]:
            values[key]=int(values[key])
            if not lo<=values[key]<=hi: raise ValueError(labels[key])
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',values['highlight_color']):raise ValueError('Цвет: #RRGGBB')
        bot.validate_options(values)
        return values

    def apply():
        try:
            values=collect()
            if not 5<=int(app.length.get())<=3600:raise ValueError('Длина части: 5–3600 секунд')
        except ValueError as error:
            messagebox.showerror('Настройки',str(error),parent=window);return
        old=app.options;app.options=values
        try:app.save_settings()
        except OSError as error:
            app.options=old;messagebox.showerror('Настройки',str(error),parent=window);return
        app.draw_preview()
        window.destroy()

    def save_preset():
        try: values=collect()
        except ValueError as error:
            messagebox.showerror('Пресет',str(error),parent=window);return
        path=filedialog.asksaveasfilename(parent=window,defaultextension='.json',initialdir=bot.ROOT/'presets',filetypes=[('Пресет','*.json')])
        if path:
            try:Path(path).write_text(json.dumps({'options':values,'colors':app.colors,'clip_seconds':app.length.get(),'mode':app.mode.get()},ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError as error:messagebox.showerror('Пресет',str(error),parent=window)

    def load_preset():
        path=filedialog.askopenfilename(parent=window,initialdir=bot.ROOT/'presets',filetypes=[('Пресет','*.json')])
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding='utf-8'))
            values={**DEFAULTS,**data['options']}
            bot.validate_options(values)
            for key,mapping in choices.items():
                if values[key] not in mapping.values():raise ValueError(labels[key])
            colors=data.get('colors',{})
            if not isinstance(colors,dict):raise ValueError('Цвета')
            from captions import ass_color
            for key in ('text_color','outline_color'):
                if key in colors:ass_color(colors[key])
            seconds=int(data.get('clip_seconds',60))
            if not 5<=seconds<=3600:raise ValueError('Длина части: 5–3600 секунд')
            placement.clear();placement.update({key:values[key] for key in ('banner_x','banner_y') if key in values})
            for key,field in fields.items():
                if key in choices: field.set(next(k for k,v in choices[key].items() if v==values[key]))
                elif isinstance(field,NumberSlider):field.set(values[key])
                else: field.delete(0,'end');field.insert(0,str(values[key]))
            collect()
            app.colors.update({key:colors[key] for key in ('text_color','outline_color') if key in colors})
            app.length.set(str(data.get('clip_seconds',60)))
            if data.get('mode') in app.mode_names:app.mode.set(data['mode'])
            app.draw_preview()
            live.request()
        except (OSError,ValueError,KeyError,StopIteration,TypeError,OverflowError) as error:messagebox.showerror('Пресет','Некорректный файл: '+str(error),parent=window)
    selector.set('Видео');section('Видео')
    from live_preview import LivePreview
    live=LivePreview(content,app,collect)
    def banner_changed(options):
        placement.clear();placement.update({key:options[key] for key in ('banner_x','banner_y') if key in options})
        fields['banner_size'].set(options['banner_size'])
        fields['banner_position'].set('На кадре')
    live.on_banner_change=banner_changed
    window.live_preview=live
    for field in fields.values():
        if isinstance(field,ctk.CTkOptionMenu):
            field.configure(command=lambda value:live.request())
        elif isinstance(field,NumberSlider):
            field.callback=live.request
        else:
            field.bind('<KeyRelease>',live.request)
    (bot.ROOT/'presets').mkdir(exist_ok=True)
    Button(preset_bar,text='Сохранить пресет',command=save_preset).pack(fill='x',padx=10,pady=(20,8))
    Button(preset_bar,text='Загрузить пресет',command=load_preset).pack(fill='x',padx=10,pady=8)
    Button(window,text='Применить',height=42,command=apply).grid(row=1,column=0,sticky='ew',padx=20,pady=(0,20))


def import_files(app, paths):
    if app.is_busy():
        messagebox.showinfo('Импорт','Дождитесь окончания обработки.');return
    sources=[Path(name) for name in paths if Path(name).is_file() and Path(name).suffix.lower() in bot.VIDEO]
    if not sources:return
    destination='input' if app.mode.get()=='Баннер + субтитры' else 'long_input'
    cancel=threading.Event();app.tool_stop=cancel
    app.messages.put(('import_started',))
    def work():
        count=0;errors=[]
        try:
            from platform_utils import processing_lock
            with processing_lock(bot.ROOT):
                for index,source in enumerate(sources):
                    if cancel.is_set():break
                    target=bot.ROOT/destination/source.name
                    if source.resolve()==target.resolve():continue
                    staged=None
                    try:
                        if target.exists():raise ValueError('Файл уже существует: '+source.name)
                        stamp=(source.stat().st_size,source.stat().st_mtime_ns);copied=0
                        with tempfile.NamedTemporaryFile(dir=target.parent,suffix='.copying',delete=False) as output:
                            staged=Path(output.name)
                            with source.open('rb') as incoming:
                                while block:=incoming.read(1024*1024):
                                    if cancel.is_set():break
                                    output.write(block);copied+=len(block)
                                    app.report_progress((index+min(1,copied/max(1,stamp[0])))/len(sources),'Импорт: '+source.name,index,len(sources))
                        if cancel.is_set():break
                        if (source.stat().st_size,source.stat().st_mtime_ns)!=stamp:raise ValueError('Файл изменился во время копирования: '+source.name)
                        shutil.copystat(source,staged);staged.replace(target);count+=1
                    except (OSError,ValueError) as error:errors.append(str(error))
                    finally:
                        if staged is not None:staged.unlink(missing_ok=True)
        except (OSError,ValueError) as error:errors.append(str(error))
        finally:
            for error in errors:app.messages.put('Ошибка импорта: '+error)
            app.messages.put(('import_done',count,len(errors),cancel.is_set()))
    app.tool_worker=threading.Thread(target=work,daemon=True);app.tool_worker.start()
