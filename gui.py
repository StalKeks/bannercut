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
        root.title('BannerCut')
        root.geometry('1080x820')
        root.minsize(960, 760)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)
        root.configure(fg_color='#0c0e14')
        try:
            saved = json.loads((bot.ROOT / 'settings.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = {}
        self.options = {**studio_tools.DEFAULTS, **saved.get('options', {})}
        self.mode_names = {'Всё сразу': 'all', 'Нарезка': 'split', 'Баннер + субтитры': 'banner'}
        self.mode = tk.StringVar(value=next((k for k,v in self.mode_names.items() if v == saved.get('mode')), 'Всё сразу'))
        self.length = tk.StringVar(value=str(saved.get('clip_seconds', 60)))
        self.colors = {'text_color': saved.get('text_color', '#FFFFFF'), 'outline_color': saved.get('outline_color', '#000000')}
        header = ctk.CTkFrame(root, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=32, pady=(22, 16))
        ctk.CTkLabel(header, text='B', width=44, height=44, corner_radius=14, fg_color='#8b5cf6', font=('Segoe UI', 25, 'bold')).pack(side='left', padx=(0, 14))
        title = ctk.CTkFrame(header, fg_color='transparent')
        title.pack(side='left')
        ctk.CTkLabel(title, text='BannerCut', font=('Segoe UI', 25, 'bold')).pack(anchor='w')
        ctk.CTkLabel(title, text='Твоя студия коротких видео', text_color='#8e96ac', font=('Segoe UI', 12)).pack(anchor='w')
        Button(header, text='i', width=36, height=36, corner_radius=18, fg_color='#202432', hover_color='#30364a', command=self.show_help, font=('Segoe UI', 17, 'bold')).pack(side='right')
        workspace = ctk.CTkFrame(root, fg_color='transparent')
        workspace.grid(row=1, column=0, sticky='nsew', padx=32)
        workspace.grid_columnconfigure(0, weight=1, uniform='column')
        workspace.grid_columnconfigure(1, weight=1, uniform='column')
        workspace.grid_rowconfigure(1, weight=1)
        settings = ctk.CTkFrame(workspace, fg_color='#161a25', corner_radius=20)
        settings.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        ctk.CTkLabel(settings, text='Обработка', font=('Segoe UI', 19, 'bold')).pack(anchor='w', padx=24, pady=(20, 4))
        ctk.CTkLabel(settings, text='Выбери, что сделать с видео', text_color='#8e96ac').pack(anchor='w', padx=24)
        self.mode_select = ctk.CTkSegmentedButton(settings, values=list(self.mode_names), variable=self.mode, height=40, corner_radius=10,
            selected_color='#7954d9', selected_hover_color='#906bf0', unselected_color='#222838', unselected_hover_color='#30384c', fg_color='#222838', font=('Segoe UI', 12))
        self.mode_select.pack(fill='x', padx=24, pady=18)
        row = ctk.CTkFrame(settings, fg_color='transparent')
        row.pack(fill='x', padx=24)
        ctk.CTkLabel(row, text='Длина части', font=('Segoe UI', 14, 'bold')).pack(side='left')
        ctk.CTkLabel(row, text='сек', text_color='#8e96ac').pack(side='right', padx=(8, 0))
        self.spin = ctk.CTkEntry(row, textvariable=self.length, width=82, height=40, corner_radius=10, border_width=1, border_color='#353c50', fg_color='#10141e', justify='center', font=('Segoe UI', 16, 'bold'))
        self.spin.pack(side='right')
        ctk.CTkLabel(settings, text='5–3600 секунд · реклама добавляется сверху', text_color='#8e96ac', font=('Segoe UI', 11)).pack(anchor='w', padx=24, pady=(10, 22))
        appearance = ctk.CTkFrame(workspace, fg_color='#161a25', corner_radius=20)
        appearance.grid(row=0, column=1, sticky='nsew', padx=(10, 0))
        ctk.CTkLabel(appearance, text='Субтитры', font=('Segoe UI', 19, 'bold')).pack(anchor='w', padx=24, pady=(20, 4))
        ctk.CTkLabel(appearance, text='Твой стиль в каждом кадре', text_color='#8e96ac').pack(anchor='w', padx=24)
        self.preview = tk.Canvas(appearance, height=64, bg='#10141e', highlightthickness=0)
        self.preview.pack(fill='x', padx=24, pady=(16, 12))
        self.preview.bind('<Configure>', lambda event: self.draw_preview())
        colors = ctk.CTkFrame(appearance, fg_color='transparent')
        colors.pack(fill='x', padx=24, pady=(0, 22))
        self.color_buttons = []
        for key, label in [('text_color', '●  Цвет текста'), ('outline_color', '●  Обводка')]:
            button = Button(colors, text=label, height=38, corner_radius=10, fg_color='#252c3e', hover_color='#35405a', command=lambda k=key: self.choose_color(k))
            button.pack(side='left', fill='x', expand=True, padx=(0, 8))
            self.color_buttons.append((key, button))
        journal = ctk.CTkFrame(workspace, fg_color='#161a25', corner_radius=20)
        journal.grid(row=1, column=0, columnspan=2, sticky='nsew', pady=(20, 0))
        bar = ctk.CTkFrame(journal, fg_color='transparent')
        bar.pack(fill='x', padx=22, pady=(18, 12))
        ctk.CTkLabel(bar, text='Медиа и очередь', font=('Segoe UI', 18, 'bold')).pack(side='left')
        self.status = ctk.CTkLabel(bar, text='●  Готов к работе', text_color='#a4adc2', fg_color='#242a39', corner_radius=12, padx=12, height=30)
        self.status.pack(side='right')
        folders = ctk.CTkFrame(journal, fg_color='transparent')
        folders.pack(fill='x', padx=22, pady=(0, 14))
        for folder, label in [('long_input','Длинные видео'), ('input','Короткие видео'), ('banner','Баннер'), ('output','Результаты ↗')]:
            (bot.ROOT / folder).mkdir(exist_ok=True)
            Button(folders, text=label, height=38, corner_radius=10, fg_color='#242b3c', hover_color='#343f58', command=lambda f=folder: open_path(bot.ROOT / f)).pack(side='left', fill='x', expand=True, padx=(0, 8))
        tabs=ctk.CTkTabview(journal,fg_color='#10141e',height=80)
        tabs.pack(fill='both',expand=True,padx=22,pady=(0,12))
        self.queue_view=QueueView(tabs.add('Очередь'),self)
        self.queue_view.pack(fill='both',expand=True)
        log_tab=tabs.add('Журнал')
        self.log = ctk.CTkTextbox(log_tab, height=40, fg_color='#10141e', text_color='#bec8dc', corner_radius=12, border_width=0, font=('Consolas', 12), wrap='word', state='disabled')
        self.log.pack(fill='both', expand=True, padx=22, pady=(0, 20))
        self.log.tag_config('error', foreground='#ff8f9f')
        self.log.tag_config('success', foreground='#73dcb1')
        self.progress_bar = ctk.CTkProgressBar(root, height=6, fg_color='#242b3c', progress_color='#8b5cf6')
        self.progress_bar.grid(row=2, column=0, sticky='ew', padx=32, pady=(12, 0))
        self.progress_bar.set(0)
        footer = ctk.CTkFrame(root, fg_color='transparent')
        footer.grid(row=3, column=0, sticky='ew', padx=32, pady=16)
        ctk.CTkLabel(footer, text='Автостоп после очереди\nИсходники удаляются после успешной обработки', text_color='#8e96ac', justify='left', font=('Segoe UI', 11)).pack(side='left')
        self.stop_button = Button(footer, text='Остановить', width=130, height=46, corner_radius=13, fg_color='#242b3c', hover_color='#343f58', command=self.request_stop, state='disabled')
        self.stop_button.pack(side='right', padx=(12, 0))
        self.start_button = Button(footer, text='▶  Начать обработку', width=210, height=46, corner_radius=13, fg_color='#8b5cf6', hover_color='#a078fa', font=('Segoe UI', 14, 'bold'), command=self.start)
        self.start_button.pack(side='right')
        tools = ctk.CTkFrame(root, fg_color='transparent')
        tools.grid(row=4, column=0, sticky='ew', padx=32, pady=(0,16))
        for title, action in [('Оформление и пресеты', lambda: studio_tools.settings_window(self)), ('Предпросмотр видео',lambda: studio_tools.preview(self)), ('Добавить видео',self.add_files)]:
            Button(tools,text=title,height=32,command=action).pack(side='left',padx=(0,10))
        more = ctk.CTkFrame(root, fg_color='transparent')
        more.grid(row=5,column=0,sticky='ew',padx=32,pady=(0,12))
        for title, action in [('Редактор субтитров',lambda:subtitle_editor.open_editor(self)),('Продолжить очередь',self.resume_queue),('Обновления',lambda:updates.check(self))]:
            Button(more,text=title,command=action).pack(side='left',padx=(0,10))
        try:
            from tkinterdnd2 import DND_FILES
            root.drop_target_register(DND_FILES)
            root.dnd_bind('<<Drop>>', lambda event: studio_tools.import_files(self, root.tk.splitlist(event.data)))
        except (AttributeError, tk.TclError):
            self.append('Перетаскивание недоступно. Используйте «Добавить видео».')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.append('Выбери режим, добавь видео и нажми «Начать обработку».')
        root.after(150, self.poll)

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

    def draw_preview(self):
        self.preview.delete('all')
        x, y = self.preview.winfo_width() / 2, 32
        for dx, dy in [(-2,0),(2,0),(0,-2),(0,2),(-2,-2),(2,2)]:
            self.preview.create_text(x+dx, y+dy, text='ТВОИ НОВЫЕ СУБТИТРЫ', fill=self.colors['outline_color'], font=('Segoe UI', 17, 'bold'))
        self.preview.create_text(x, y, text='ТВОИ НОВЫЕ СУБТИТРЫ', fill=self.colors['text_color'], font=('Segoe UI', 17, 'bold'))

    def choose_color(self, key):
        if getattr(self, 'color_window', None) is not None and self.color_window.winfo_exists():
            self.color_window.lift()
            return
        window = ctk.CTkToplevel(self.root)
        self.color_window = window
        window.title('Цвет текста' if key == 'text_color' else 'Цвет обводки')
        window.geometry('460x550')
        window.resizable(False, False)
        window.configure(fg_color='#0c0e14')
        window.transient(self.root)
        panel = ctk.CTkFrame(window, fg_color='transparent')
        panel.pack(fill='both', expand=True, padx=26, pady=24)
        ctk.CTkLabel(panel, text=window.title(), font=('Segoe UI', 22, 'bold')).pack(anchor='w')
        ctk.CTkLabel(panel, text='Выбери оттенок для своих роликов', text_color='#8e96ac').pack(anchor='w', pady=(4, 18))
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
                             fg_color='#161a25', border_color='#353c50', font=('Consolas', 16))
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
                    button.configure(text_color=self.colors[key])
            self.draw_preview()
            window.destroy()

        actions = ctk.CTkFrame(panel, fg_color='transparent')
        actions.pack(fill='x', side='bottom')
        Button(actions, text='Отмена', width=125, height=42, corner_radius=12,
                      fg_color='#242b3c', hover_color='#343f58', command=window.destroy).pack(side='left')
        Button(actions, text='Применить', width=210, height=42, corner_radius=12,
                      fg_color='#8b5cf6', hover_color='#a078fa', command=apply).pack(side='right')
        window.bind('<Escape>', lambda event: window.destroy())

    def show_help(self):
        if getattr(self, 'help_window', None) is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            return
        window = ctk.CTkToplevel(self.root)
        self.help_window = window
        window.title('Как пользоваться · BannerCut')
        window.geometry('700x650')
        window.configure(fg_color='#0c0e14')
        window.transient(self.root)
        ctk.CTkLabel(window, text='Всё о BannerCut', font=('Segoe UI', 24, 'bold')).pack(anchor='w', padx=26, pady=24)
        text = ctk.CTkTextbox(window, fg_color='#161a25', corner_radius=16, wrap='word', font=('Segoe UI', 14))
        text.pack(fill='both', expand=True, padx=26)
        text.insert('1.0', (bot.RESOURCE / 'GUIDE.txt').read_text(encoding='utf-8'))
        text.configure(state='disabled')
        Button(window, text='Понятно', height=42, corner_radius=12, fg_color='#8b5cf6', command=window.destroy).pack(anchor='e', padx=26, pady=20)
        window.bind('<Escape>', lambda event: window.destroy())

    def append(self, text):
        self.log.configure(state='normal')
        tag = 'error' if any(word in text.lower() for word in ('ошибка', 'error', 'traceback')) else 'success' if any(word in text.lower() for word in ('готово:', 'нарезано', 'удалён')) else ''
        self.log.insert('end', text.rstrip() + '\n', tag)
        self.log.see('end')
        self.log.configure(state='disabled')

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
                self.queue_view.set_stage(stage)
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
            self.status.configure(text='●  Остановлен', text_color='#9299ad')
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
