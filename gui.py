import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox
import re
import traceback
import bot
from platform_utils import open_path
import studio_tools
from queue_view import QueueView
import subtitle_editor
import updates
import notifications
import customtkinter as ctk
from ui import Button, NumberSlider
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme(str(bot.RESOURCE / 'theme.json'))


class App:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.tool_worker = None
        self.stop = threading.Event()
        self.messages = queue.Queue()
        self.closing = False
        self.queue_window=None
        self.queue_view=None
        self.log=None
        self.log_history=[]
        root.title('BannerCut')
        root.geometry('1100x760')
        root.minsize(940,680)
        root.configure(fg_color='#0c0f12')
        root.grid_columnconfigure(1,weight=1)
        root.grid_rowconfigure(0,weight=1)
        try:
            saved=json.loads((bot.ROOT/'settings.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):saved={}
        self.options={**studio_tools.DEFAULTS,**saved.get('options',{})}
        self.mode_names={'Всё сразу':'all','Нарезка':'split','Баннер + субтитры':'banner'}
        self.mode=tk.StringVar(value=next((k for k,v in self.mode_names.items() if v==saved.get('mode')),'Всё сразу'))
        self.length=tk.StringVar(value=str(saved.get('clip_seconds',60)))
        self.colors={'text_color':saved.get('text_color','#FFFFFF'),'outline_color':saved.get('outline_color','#000000')}
        for folder in ('input','output','banner','long_input'):(bot.ROOT/folder).mkdir(exist_ok=True)
        sidebar=ctk.CTkFrame(root,width=184,corner_radius=0,fg_color='#12171b')
        sidebar.grid(row=0,column=0,sticky='ns');sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0,weight=1);sidebar.grid_rowconfigure(8,weight=1)
        brand=ctk.CTkFrame(sidebar,fg_color='transparent');brand.grid(row=0,column=0,sticky='ew',padx=20,pady=(28,36))
        ctk.CTkLabel(brand,text='b /',font=('Segoe UI',31,'bold'),text_color='#c0ed89').pack(anchor='w')
        ctk.CTkLabel(brand,text='BANNERCUT',font=('Segoe UI',13,'bold'),text_color='#ecf0e9').pack(anchor='w',pady=(4,0))
        ctk.CTkLabel(sidebar,text='РАБОЧЕЕ ПРОСТРАНСТВО',font=('Segoe UI',8,'bold'),text_color='#77847f').grid(row=1,column=0,padx=20,sticky='w',pady=(0,10))
        for row,(title,action) in enumerate([('Студия',lambda:None),('Очередь',self.show_queue),('Оформление',lambda:studio_tools.settings_window(self)),('Предпросмотр',lambda:studio_tools.preview(self)),('Субтитры',lambda:subtitle_editor.open_editor(self)),('Результаты ↗',lambda:open_path(bot.ROOT/'output'))],2):
            Button(sidebar,text=title,anchor='w',width=144,height=42,fg_color='#29392d' if row==2 else 'transparent',hover_color='#253029',text_color='#c0ed89' if row==2 else '#b3beb8',command=action).grid(row=row,column=0,sticky='ew',padx=12,pady=3)
        for row,(title,action) in enumerate([('Папки проекта',self.show_files),('Продолжить очередь',self.resume_queue),('Помощь',self.show_help),('Обновления',lambda:updates.check(self))],9):
            Button(sidebar,text=title,anchor='w',height=32,fg_color='transparent',hover_color='#253029',text_color='#8c9993',font=('Segoe UI',11),command=action).grid(row=row,column=0,sticky='ew',padx=12,pady=2)
        ctk.CTkLabel(sidebar,text='ЛОКАЛЬНО · БЕЗ ОБЛАКА',font=('Segoe UI',8,'bold'),text_color='#61716a').grid(row=13,column=0,padx=20,pady=(14,24),sticky='w')
        shell=ctk.CTkFrame(root,fg_color='transparent');shell.grid(row=0,column=1,sticky='nsew',padx=30,pady=24)
        shell.grid_columnconfigure(0,weight=1);shell.grid_rowconfigure(2,weight=1)
        header=ctk.CTkFrame(shell,fg_color='transparent');header.grid(row=0,column=0,sticky='ew',pady=(0,22))
        ctk.CTkLabel(header,text='СТУДИЯ  /  НОВЫЙ ЭКСПОРТ',text_color='#82918a',font=('Segoe UI',10,'bold')).pack(side='left')
        self.status=ctk.CTkLabel(header,text='● Готов к работе',text_color='#b6c7b9',font=('Segoe UI',10),fg_color='#1b2620',corner_radius=14,height=28,padx=12);self.status.pack(side='right')
        intro=ctk.CTkFrame(shell,fg_color='transparent');intro.grid(row=1,column=0,sticky='ew',pady=(0,24))
        ctk.CTkLabel(intro,text='Из исходника —\nв готовые ролики.',font=('Segoe UI',29,'bold'),text_color='#eef2e9',justify='left').pack(anchor='w')
        ctk.CTkLabel(intro,text='Видео, баннер и субтитры — в одном потоке.',text_color='#88998f',font=('Segoe UI',12)).pack(anchor='w',pady=(10,0))
        content=ctk.CTkFrame(shell,fg_color='transparent');content.grid(row=2,column=0,sticky='nsew')
        content.grid_columnconfigure(0,weight=3,uniform='workspace');content.grid_columnconfigure(1,weight=2,uniform='workspace');content.grid_rowconfigure(0,weight=1)
        left=ctk.CTkFrame(content,fg_color='transparent');left.grid(row=0,column=0,sticky='nsew',padx=(0,18));left.grid_columnconfigure(0,weight=1);left.grid_rowconfigure(0,weight=1)
        drop=ctk.CTkFrame(left,fg_color='#171f1c',corner_radius=20,border_width=1,border_color='#344537');drop.grid(row=0,column=0,sticky='nsew',pady=(0,16))
        ctk.CTkLabel(drop,text='↗',font=('Segoe UI',34),text_color='#c0ed89').pack(pady=(16,2))
        ctk.CTkLabel(drop,text='Твои исходники — сюда',font=('Segoe UI',17,'bold'),text_color='#edf2e9').pack()
        ctk.CTkLabel(drop,text='Перетащи видео в окно или выбери файлы',font=('Segoe UI',11),text_color='#8a9b90').pack(pady=(6,14))
        Button(drop,text='+  Добавить видео',width=180,height=38,fg_color='#c0ed89',hover_color='#d1f5aa',text_color='#172014',command=self.add_files).pack(pady=(0,16))
        self.media_summary=ctk.CTkLabel(drop,text='',text_color='#81928a',font=('Segoe UI',10));self.media_summary.pack(pady=(0,12))
        recipe=ctk.CTkFrame(left,fg_color='#171c20',corner_radius=18);recipe.grid(row=1,column=0,sticky='ew')
        mode_row=ctk.CTkFrame(recipe,fg_color='transparent');mode_row.pack(fill='x',padx=18,pady=(15,12))
        ctk.CTkLabel(mode_row,text='Сценарий',font=('Segoe UI',12),text_color='#a1afa7').pack(side='left')
        self.mode_select=ctk.CTkOptionMenu(mode_row,values=list(self.mode_names),variable=self.mode,width=190,height=34,fg_color='#252f2b',button_color='#303e35',button_hover_color='#3e5044',dropdown_fg_color='#1c2721',dropdown_hover_color='#344537');self.mode_select.pack(side='right')
        length_row=ctk.CTkFrame(recipe,fg_color='transparent');length_row.pack(fill='x',padx=18,pady=(0,14))
        ctk.CTkLabel(length_row,text='Длина части',font=('Segoe UI',12),text_color='#a1afa7').pack(side='left')
        ctk.CTkLabel(length_row,text='сек',text_color='#76897c',font=('Segoe UI',11)).pack(side='right',padx=(8,0))
        self.spin=ctk.CTkEntry(length_row,textvariable=self.length,width=66,height=34,fg_color='#101613',border_color='#344537',border_width=1,corner_radius=8,justify='center',font=('Segoe UI',15,'bold'));self.spin.pack(side='right')
        ctk.CTkLabel(recipe,text='Реклама добавляется сверх выбранной длины',text_color='#6f8276',font=('Segoe UI',10)).pack(anchor='w',padx=18,pady=(0,14))
        look=ctk.CTkFrame(content,fg_color='#171c20',corner_radius=20);look.grid(row=0,column=1,sticky='nsew')
        titlebar=ctk.CTkFrame(look,fg_color='transparent');titlebar.pack(fill='x',padx=18,pady=(16,6))
        ctk.CTkLabel(titlebar,text='Твой стиль',font=('Segoe UI',16,'bold'),text_color='#e6ece3').pack(side='left')
        ctk.CTkLabel(titlebar,text='9:16',font=('Segoe UI',10),text_color='#84988a').pack(side='right')
        self.preview=tk.Canvas(look,bg='#171c20',highlightthickness=0,height=190);self.preview.pack(fill='both',expand=True,padx=14,pady=4);self.preview.bind('<Configure>',lambda event:self.draw_preview())
        swatches=ctk.CTkFrame(look,fg_color='transparent');swatches.pack(fill='x',padx=18,pady=(6,8))
        self.color_buttons=[]
        ctk.CTkLabel(swatches,text='Субтитры',font=('Segoe UI',10),text_color='#82968a').pack(side='left')
        for key,label in [('text_color','Aa'),('outline_color','◯')]:
            button=Button(swatches,text=label,width=40,height=30,fg_color='#273129',hover_color='#38483b',text_color='#d3dfd1',command=lambda k=key:self.choose_color(k));button.pack(side='right',padx=(6,0));self.color_buttons.append((key,button))
        Button(look,text='Настроить оформление  ↗',height=36,fg_color='#263229',hover_color='#36483a',text_color='#c0d1c0',command=lambda:studio_tools.settings_window(self)).pack(fill='x',padx=18,pady=(0,16))
        bottom=ctk.CTkFrame(shell,fg_color='transparent');bottom.grid(row=3,column=0,sticky='ew',pady=(20,0));bottom.grid_columnconfigure(0,weight=1)
        self.stage_label=ctk.CTkLabel(bottom,text='Готов к следующему ролику',text_color='#9bad9f',font=('Segoe UI',11),anchor='w');self.stage_label.grid(row=0,column=0,sticky='ew',padx=(0,20))
        self.progress_bar=ctk.CTkProgressBar(bottom,height=4,fg_color='#26312b',progress_color='#c0ed89');self.progress_bar.grid(row=1,column=0,sticky='ew',padx=(0,20),pady=(8,8));self.progress_bar.set(0)
        self.stop_button=Button(bottom,text='■',width=44,height=44,fg_color='#26302b',hover_color='#39433d',text_color='#a3b5a5',state='disabled',command=self.request_stop);self.stop_button.grid(row=0,column=1,rowspan=2,padx=(0,10))
        self.start_button=Button(bottom,text='Создать ролики  →',width=186,height=44,fg_color='#c0ed89',hover_color='#d1f5aa',text_color='#172014',font=('Segoe UI',13,'bold'),command=self.start);self.start_button.grid(row=0,column=2,rowspan=2)
        root.protocol('WM_DELETE_WINDOW',self.close)
        try:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES);root.dnd_bind('<<Drop>>',lambda event:studio_tools.import_files(self,root.tk.splitlist(event.data)))
        except (AttributeError,tk.TclError):pass
        self.append('Студия готова. Добавьте видео и выберите сценарий.')
        root.after(150,self.poll);root.after(100,self.refresh_summary)

    def refresh_summary(self):
        try:
            long_count=sum(p.suffix.lower() in bot.VIDEO for p in (bot.ROOT/'long_input').iterdir())
            short_count=sum(p.suffix.lower() in bot.VIDEO or bot.segments.is_segment(p) for p in (bot.ROOT/'input').iterdir())
            banners=sum(p.suffix.lower() in bot.VIDEO|bot.IMAGE for p in (bot.ROOT/'banner').iterdir())
            self.media_summary.configure(text=f'{long_count+short_count} видео добавлено  ·  '+('баннер готов' if banners==1 else 'добавь один баннер'))
        except OSError:pass
        self.root.after(2000,self.refresh_summary)

    def show_files(self):
        if getattr(self,'files_window',None) is not None and self.files_window.winfo_exists():self.files_window.lift();return
        window=ctk.CTkToplevel(self.root);self.files_window=window;window.title('Папки проекта');window.geometry('440x380');window.configure(fg_color='#0c0f12');window.transient(self.root)
        ctk.CTkLabel(window,text='Всё на своих местах',font=('Segoe UI',23,'bold')).pack(anchor='w',padx=24,pady=(22,16))
        for folder,title in [('long_input','Длинные исходники'),('input','Короткие видео'),('banner','Рекламный баннер'),('output','Готовые ролики')]:
            Button(window,text=title+'  ↗',anchor='w',height=48,fg_color='#1c2721',hover_color='#303f34',command=lambda f=folder:open_path(bot.ROOT/f)).pack(fill='x',padx=24,pady=5)

    def show_queue(self):
        if self.queue_window is not None and self.queue_window.winfo_exists():self.queue_window.deiconify();self.queue_window.lift();return
        window=ctk.CTkToplevel(self.root);self.queue_window=window;window.title('Очередь · BannerCut');window.geometry('620x540');window.minsize(540,420);window.configure(fg_color='#0c0f12');window.transient(self.root)
        top=ctk.CTkFrame(window,fg_color='transparent');top.pack(fill='x',padx=22,pady=(20,10))
        ctk.CTkLabel(top,text='Твои ролики',font=('Segoe UI',23,'bold')).pack(side='left')
        ctk.CTkLabel(top,text='ОЧЕРЕДЬ ЭКСПОРТА',font=('Segoe UI',9,'bold'),text_color='#85998a').pack(side='right')
        self.queue_status=ctk.CTkLabel(window,text=self.stage_label.cget('text'),text_color='#8b9e8f',font=('Segoe UI',10),anchor='w')
        self.queue_status.pack(fill='x',padx=24,pady=(0,6))
        self.queue_progress=ctk.CTkProgressBar(window,height=3,fg_color='#26312b',progress_color='#c0ed89');self.queue_progress.pack(fill='x',padx=24,pady=(0,4));self.queue_progress.set(self.progress_bar.get())
        tabs=ctk.CTkTabview(window,fg_color='#121915');tabs.pack(fill='both',expand=True,padx=18,pady=(0,18))
        self.queue_view=QueueView(tabs.add('Ролики'),self);self.queue_view.pack(fill='both',expand=True)
        self.log=ctk.CTkTextbox(tabs.add('Журнал'),fg_color='#121915',text_color='#b7c7b9',font=('Consolas',11),wrap='word');self.log.pack(fill='both',expand=True)
        self.log.tag_config('error',foreground='#eea398');self.log.tag_config('success',foreground='#c0ed89')
        for line in self.log_history:self.log.insert('end',line+'\n')
        self.log.configure(state='disabled')
        def close_queue():
            self.queue_view=None;self.log=None;self.queue_window=None;window.destroy()
        window.protocol('WM_DELETE_WINDOW',close_queue)

    def is_busy(self):
        return any(worker is not None and worker.is_alive() for worker in (self.worker,self.tool_worker))

    def retry_video(self,path):
        if self.is_busy():
            messagebox.showinfo('Очередь','Дождитесь окончания текущей задачи.');return
        self.once_names=[path.name]
        self.start()

    def resume_queue(self):
        if self.is_busy():return
        path=bot.ROOT/'queue.json'
        if not path.exists():
            messagebox.showinfo('Очередь','Сохранённой очереди пока нет.');return
        try:
            data=json.loads(path.read_text(encoding='utf-8'))
            self.length.set(str(data['clip_seconds']))
            self.mode.set(next(k for k,v in self.mode_names.items() if v==data['mode']))
            restored=dict(data.get('options',{}))
            self.once_names=restored.pop('only_names',None)
            self.options={**studio_tools.DEFAULTS,**restored}
            for key in ('text_color','outline_color'):
                if key in data:self.colors[key]=data[key]
            self.draw_preview()
            self.start()
        except (ValueError,KeyError,StopIteration) as error:messagebox.showerror('Очередь',str(error))

    def add_files(self):
        from tkinter import filedialog
        studio_tools.import_files(self, filedialog.askopenfilenames(filetypes=[('Видео', '*.mp4 *.mov *.mkv *.webm *.avi *.m4v')]))

    def save_settings(self):
        (bot.ROOT/'settings.json').write_text(json.dumps({'clip_seconds':int(self.length.get()), 'mode':self.mode_names[self.mode.get()], **self.colors, 'options':self.options}), encoding='utf-8')

    def report_progress(self, fraction, stage, completed, total):
        self.messages.put(('progress', fraction, stage, completed, total))

    def update_color_buttons(self):
        for key,button in getattr(self,'color_buttons',[]):
            color=self.colors[key]
            rgb=[int(color[i:i+2],16) for i in (1,3,5)]
            button.configure(fg_color=color,hover_color=color,text_color='#132013' if sum(rgb)>380 else '#e5efe1',border_width=1,border_color='#4a5e4f')

    def draw_preview(self):
        self.update_color_buttons()
        canvas=self.preview;canvas.delete('all')
        width=max(180,canvas.winfo_width());height=max(120,canvas.winfo_height())
        h=min(height-12,260);w=h*9/16;x=(width-w)/2;y=(height-h)/2
        canvas.create_rectangle(x,y,x+w,y+h,fill='#0d1512',outline='#3c5041',width=1)
        for i in range(12):
            cy=y+h*.1+i*h*.07
            canvas.create_line(x+8,cy,x+w-8,cy-h*.12,fill='#20372a',width=1)
        canvas.create_text(x+w*.13,y+h*.12,text='b /',fill='#bded88',font=('Segoe UI',max(10,int(h*.065)),'bold'),anchor='w')
        bw=w*float(self.options.get('banner_size',60))/100;bx=x+(w-bw)/2;bh=h*.14
        by=y+h*{'top':.12,'bottom':.68}.get(self.options.get('banner_position'),.44)
        canvas.create_rectangle(bx,by,bx+bw,by+bh,fill='#c0ed89',outline='')
        canvas.create_text(x+w/2,by+bh/2,text='ТВОЙ БАННЕР',fill='#172314',font=('Segoe UI',max(7,int(h*.037)),'bold'))
        size=max(7,int(h*.038));tx=x+w/2;ty=y+h*.8
        for dx,dy in [(-1,0),(1,0),(0,-1),(0,1)]:canvas.create_text(tx+dx,ty+dy,text='ТВОЯ ИСТОРИЯ',fill=self.colors['outline_color'],font=('Segoe UI',size,'bold'))
        canvas.create_text(tx,ty,text='ТВОЯ ИСТОРИЯ',fill=self.colors['text_color'],font=('Segoe UI',size,'bold'))
        canvas.create_text(x+w/2,y+h*.92,text='СХЕМА КАДРА',fill='#738b78',font=('Segoe UI',7))

    def choose_color(self, key):
        if getattr(self, 'color_window', None) is not None and self.color_window.winfo_exists():
            self.color_window.lift()
            return
        window = ctk.CTkToplevel(self.root)
        self.color_window = window
        window.title('Цвет текста' if key == 'text_color' else 'Цвет обводки')
        window.geometry('460x550')
        window.resizable(False, False)
        window.configure(fg_color='#0c0f12')
        window.transient(self.root)
        panel = ctk.CTkFrame(window, fg_color='transparent')
        panel.pack(fill='both', expand=True, padx=26, pady=24)
        ctk.CTkLabel(panel, text=window.title(), font=('Segoe UI', 22, 'bold')).pack(anchor='w')
        ctk.CTkLabel(panel, text='Выбери оттенок для своих роликов', text_color='#8b9e8f').pack(anchor='w', pady=(4, 18))
        color = self.colors[key]
        swatch = ctk.CTkFrame(panel, height=66, corner_radius=16, fg_color=color)
        swatch.pack(fill='x', pady=(0, 18))
        presets = ctk.CTkFrame(panel, fg_color='transparent')
        presets.pack(fill='x', pady=(0, 16))
        hex_value = tk.StringVar(value=color)
        channels = [tk.DoubleVar(value=int(color[i:i+2], 16)) for i in (1, 3, 5)]
        error = ctk.CTkLabel(panel, text='', text_color='#ff8f9f', height=18, font=('Segoe UI', 11))

        def select(value):
            value = value.strip().upper()
            if not re.fullmatch(r'#[0-9A-F]{6}', value):
                error.configure(text='Формат цвета: #RRGGBB, например #8B5CF6')
                return False
            hex_value.set(value)
            for channel, index in zip(channels, (1, 3, 5)):
                channel.set(int(value[index:index+2], 16))
            swatch.configure(fg_color=value)
            error.configure(text='')
            return True

        def slide(_=None):
            select('#' + ''.join(f'{round(v.get()):02X}' for v in channels))

        for i, value in enumerate(('#FFFFFF', '#000000', '#8B5CF6', '#FFFF00', '#FF597A', '#45D6AC', '#56B4FF', '#FFAC54')):
            Button(presets, text='', width=38, height=34, corner_radius=10,
                          fg_color=value, hover_color=value, border_width=1, border_color='#414960',
                          command=lambda v=value: select(v)).grid(row=0, column=i, padx=4)
        for label, channel, tint in zip(('R', 'G', 'B'), channels, ('#ff597a', '#45d6ac', '#56b4ff')):
            row = ctk.CTkFrame(panel, fg_color='transparent')
            row.pack(fill='x', pady=6)
            ctk.CTkLabel(row, text=label, width=24, text_color=tint, font=('Segoe UI', 13, 'bold')).pack(side='left')
            ctk.CTkSlider(row, from_=0, to=255, number_of_steps=255, variable=channel,
                          progress_color=tint, button_color=tint, button_hover_color=tint,
                          command=slide).pack(side='left', fill='x', expand=True, padx=10)
        entry = ctk.CTkEntry(panel, textvariable=hex_value, height=42, corner_radius=12,
                             fg_color='#171e1a', border_color='#353c50', font=('Consolas', 16))
        entry.pack(fill='x', pady=(16, 0))
        entry.bind('<Return>', lambda event: select(hex_value.get()))
        entry.bind('<FocusOut>', lambda event: select(hex_value.get()))
        error.pack(anchor='w', pady=(4, 8))

        def apply():
            if not select(hex_value.get()):
                return
            self.colors[key] = hex_value.get()
            for name, button in self.color_buttons:
                if name == key:
                    self.update_color_buttons()
            self.draw_preview()
            window.destroy()

        actions = ctk.CTkFrame(panel, fg_color='transparent')
        actions.pack(fill='x', side='bottom')
        Button(actions, text='Отмена', width=125, height=42, corner_radius=12,
                      fg_color='#25332a', hover_color='#344a3b', command=window.destroy).pack(side='left')
        Button(actions, text='Применить', width=210, height=42, corner_radius=12,
                      fg_color='#c0ed89', hover_color='#d1f5aa', command=apply).pack(side='right')
        window.bind('<Escape>', lambda event: window.destroy())

    def show_help(self):
        if getattr(self, 'help_window', None) is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            return
        window = ctk.CTkToplevel(self.root)
        self.help_window = window
        window.title('Как пользоваться · BannerCut')
        window.geometry('700x650')
        window.configure(fg_color='#0c0f12')
        window.transient(self.root)
        ctk.CTkLabel(window, text='Всё о BannerCut', font=('Segoe UI', 24, 'bold')).pack(anchor='w', padx=26, pady=24)
        text = ctk.CTkTextbox(window, fg_color='#171e1a', corner_radius=16, wrap='word', font=('Segoe UI', 14))
        text.pack(fill='both', expand=True, padx=26)
        text.insert('1.0', (bot.RESOURCE / 'GUIDE.txt').read_text(encoding='utf-8'))
        text.configure(state='disabled')
        Button(window, text='Понятно', height=42, corner_radius=12, fg_color='#c0ed89', command=window.destroy).pack(anchor='e', padx=26, pady=20)
        window.bind('<Escape>', lambda event: window.destroy())

    def append(self,text):
        self.log_history.append(text.rstrip())
        if len(self.log_history)>1500:self.log_history=self.log_history[-1500:]
        if self.log is not None and self.log.winfo_exists():
            self.log.configure(state='normal')
            tag='error' if any(word in text.lower() for word in ('ошибка','error','traceback')) else 'success' if 'Готово:' in text else ''
            self.log.insert('end',text.rstrip()+'\n',tag);self.log.see('end');self.log.configure(state='disabled')

    def write(self, text):
        if text.strip():
            self.messages.put(text)
            with (bot.ROOT / 'bot.log').open('a', encoding='utf-8') as log:
                log.write(text.rstrip() + '\n')

    def flush(self):
        pass

    def start(self):
        if self.is_busy():
            return
        try:
            seconds = int(self.length.get())
            if not 5 <= seconds <= 3600:
                raise ValueError()
        except ValueError:
            messagebox.showerror('Длительность', 'Введите целое число от 5 до 3600 секунд.')
            return
        banners = [p for p in (bot.ROOT / 'banner').iterdir() if p.suffix.lower() in bot.VIDEO | bot.IMAGE]
        mode = self.mode_names[self.mode.get()]
        if mode != 'split' and len(banners) != 1:
            messagebox.showerror('Баннер', 'Положите ровно один баннер в папку banner.')
            return
        self.save_settings()
        run_options=dict(self.options)
        if getattr(self,'once_names',None):
            mode='banner'
            run_options['only_names']=self.once_names
            self.once_names=None
        self.active_options = (mode, self.colors['text_color'], self.colors['outline_color'], run_options, self.report_progress)
        self.mode_select.configure(state='disabled')
        for _, button in self.color_buttons:
            button.configure(state='disabled')
        self.progress_bar.set(0)
        self.stop.clear()
        self.start_button.configure(state='disabled')
        self.spin.configure(state='disabled')
        self.stop_button.configure(state='normal')
        self.status.configure(text='●  Обработка', text_color='#73dcb1')
        self.worker = threading.Thread(target=self.run, args=(seconds,), daemon=True)
        self.worker.start()

    def run(self, seconds):
        stdout, stderr = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = self
        try:
            bot.main(self.stop, seconds, *self.active_options)
            queue_path=bot.ROOT/'queue.json'
            if queue_path.exists() and not self.stop.is_set():
                state=json.loads(queue_path.read_text(encoding='utf-8'))
                if state.get('status')=='completed' and (state.get('completed') or state.get('mode')=='split'):
                    self.messages.put(('ready','Очередь завершена. Все видео готовы.'))
        except Exception:
            self.write(traceback.format_exc())
        finally:
            sys.stdout, sys.stderr = stdout, stderr

    def request_stop(self):
        self.stop.set()
        self.stop_button.configure(state='disabled')
        self.status.configure(text='Завершение задачи…', text_color='#edc77b')
        self.append('Остановка после текущей задачи — исходные файлы будут сохранены.')

    def poll(self):
        while not self.messages.empty():
            item = self.messages.get_nowait()
            if isinstance(item, tuple) and item[0]=='ready':
                notifications.ready(self,item[1])
            elif isinstance(item, tuple):
                _, fraction, stage, done, total = item
                self.progress_bar.set(fraction)
                if self.queue_view is not None and self.queue_view.winfo_exists():self.queue_view.set_stage(stage)
                self.stage_label.configure(text=(stage if len(stage)<55 else stage[:52]+'…'))
                if self.queue_window is not None and self.queue_window.winfo_exists():
                    self.queue_progress.set(fraction)
                    self.queue_status.configure(text=stage if len(stage)<65 else stage[:62]+'…')
                label = 'Нарезка' if stage.startswith('Нарезка') else 'Обработка'
                self.status.configure(text=f'{label} · {done}/{total} · {round(fraction*100)}%' if total else stage)
                self.root.title('BannerCut · ' + stage[:65])
            else:
                self.append(item)
        if self.worker is not None and not self.worker.is_alive():
            self.worker = None
            self.mode_select.configure(state='normal')
            for _, button in self.color_buttons:
                button.configure(state='normal')
            self.start_button.configure(state='normal')
            self.spin.configure(state='normal')
            self.stop_button.configure(state='disabled')
            self.status.configure(text='●  Остановлен', text_color='#8b9e8f')
            if self.closing:
                self.root.destroy()
                return
        if self.closing and not self.is_busy():
            self.root.destroy()
            return
        self.root.after(150, self.poll)

    def close(self):
        if getattr(self,'tool_stop',None) is not None:self.tool_stop.set()
        if self.is_busy():
            self.closing = True
            self.request_stop()
        else:
            self.root.destroy()


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        import smoke_test
        test_root = ctk.CTk()
        test_root.withdraw()
        test_app=App(test_root)
        assert test_app.queue_view is None
        test_app.show_queue()
        test_app.append('Self-test: journal works')
        test_root.update()
        assert test_app.log is not None
        studio_tools.settings_window(test_app)
        test_root.update()
        test_root.destroy()
        raise SystemExit(0)
    from tkinterdnd2 import TkinterDnD
    class DropRoot(ctk.CTk, TkinterDnD.DnDWrapper):
        def __init__(self):
            super().__init__()
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except (RuntimeError, tk.TclError):
                pass
    root = DropRoot()
    App(root)
    root.mainloop()
