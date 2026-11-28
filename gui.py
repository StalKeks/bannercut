import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser
import traceback
import bot


class App:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.stop = threading.Event()
        self.messages = queue.Queue()
        root.title('BannerCut')
        root.geometry('920x850')
        root.minsize(800, 790)
        root.configure(bg='#101116')
        root.option_add('*Font', ('Segoe UI', 11))
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', background='#101116', foreground='#e9eaf2', font=('Segoe UI', 11))
        style.configure('TFrame', background='#101116')
        style.configure('TLabel', background='#101116', foreground='#e9eaf2')
        style.configure('Card.TFrame', background='#1a1c25')
        style.configure('Card.TLabel', background='#1a1c25')
        style.configure('TButton', background='#252834', foreground='#e9eaf2',
                        borderwidth=0, padding=(20, 13), focusthickness=0)
        style.map('TButton', background=[('disabled', '#1b1d26'), ('active', '#343848')],
                  foreground=[('disabled', '#626779')])
        style.configure('Primary.TButton', background='#8b75ff', foreground='#ffffff', font=('Segoe UI', 11, 'bold'))
        style.map('Primary.TButton', background=[('disabled', '#302b48'), ('active', '#a18fff')],
                  foreground=[('disabled', '#77718d')])
        style.configure('TSpinbox', fieldbackground='#252834', background='#252834',
                        foreground='#ffffff', arrowcolor='#b0b5c7', bordercolor='#35394b',
                        padding=10, insertcolor='white')
        style.map('TSpinbox', fieldbackground=[('disabled', '#20222c')], foreground=[('disabled', '#73798c')])
        style.configure('Vertical.TScrollbar', background='#343848', troughcolor='#171920', borderwidth=0, arrowsize=12)
        body = ttk.Frame(root, padding=(32, 28))
        body.pack(fill='both', expand=True)
        heading = ttk.Frame(body)
        heading.pack(fill='x')
        ttk.Label(heading, text='▶', foreground='#a18fff', font=('Segoe UI', 28, 'bold')).pack(side='left', padx=(0, 14))
        ttk.Button(heading, text='ⓘ', width=3, command=self.show_help).pack(side='right', anchor='n')
        titles = ttk.Frame(heading)
        titles.pack(side='left')
        ttk.Label(titles, text='BannerCut', font=('Segoe UI', 26, 'bold')).pack(anchor='w')
        ttk.Label(titles, text='Из длинного видео — в готовые клипы', foreground='#9299ad').pack(anchor='w', pady=(4, 0))
        ttk.Label(body, text='01  НАСТРОЙКИ НАРЕЗКИ', foreground='#9299ad', font=('Segoe UI', 9, 'bold')).pack(anchor='w', pady=(28, 12))
        settings = bot.ROOT / 'settings.json'
        try:
            saved = json.loads(settings.read_text(encoding='utf-8'))
            seconds = saved.get('clip_seconds', 60)
        except (OSError, ValueError):
            seconds = 60
            saved = {}
        card = ttk.Frame(body, style='Card.TFrame', padding=20)
        card.pack(fill='x')
        row = ttk.Frame(card, style='Card.TFrame')
        row.pack(fill='x')
        ttk.Label(row, text='Длина части', style='Card.TLabel', font=('Segoe UI', 12, 'bold')).pack(side='left')
        self.length = tk.StringVar(value=str(seconds))
        self.spin = ttk.Spinbox(row, from_=5, to=3600, textvariable=self.length, width=8)
        self.spin.pack(side='right')
        ttk.Label(row, text='секунд', style='Card.TLabel', foreground='#9299ad').pack(side='right', padx=12)
        ttk.Label(card, text='Рекламная пауза добавляется сверх выбранной длины.', style='Card.TLabel', foreground='#9299ad').pack(anchor='w', pady=(12, 0))
        self.mode_names = {'Всё сразу': 'all', 'Только нарезать длинные': 'split', 'Баннер в короткие видео': 'banner'}
        self.mode = tk.StringVar(value=next((k for k, v in self.mode_names.items() if v == saved.get('mode')), 'Всё сразу'))
        options = ttk.Frame(card, style='Card.TFrame')
        options.pack(fill='x', pady=(14, 0))
        self.mode_select = ttk.Combobox(options, textvariable=self.mode, values=list(self.mode_names), state='readonly', width=28)
        self.mode_select.pack(side='left')
        self.colors = {'text_color': saved.get('text_color', '#FFFFFF'), 'outline_color': saved.get('outline_color', '#000000')}
        self.color_buttons = []
        for key, label in [('text_color', 'Текст'), ('outline_color', 'Обводка')]:
            button = tk.Button(options, text=label, bg=self.colors[key], fg='#111111' if key == 'text_color' else '#ffffff',
                               relief='flat', padx=14, pady=8, command=lambda k=key: self.choose_color(k))
            button.pack(side='left', padx=(10, 0))
            self.color_buttons.append((key, button))
        ttk.Label(body, text='02  МЕДИА И РЕЗУЛЬТАТЫ', foreground='#9299ad', font=('Segoe UI', 9, 'bold')).pack(anchor='w', pady=(22, 12))
        folders = ttk.Frame(body)
        folders.pack(fill='x')
        for folder, title in [('long_input', 'Длинные видео'), ('input', 'Короткие видео'), ('banner', 'Баннер'), ('output', 'Результаты')]:
            (bot.ROOT / folder).mkdir(exist_ok=True)
            ttk.Button(folders, text=title, command=lambda f=folder: os.startfile(bot.ROOT / f)).pack(side='left', fill='x', expand=True, padx=(0, 8))
        controls = ttk.Frame(body)
        controls.pack(fill='x', pady=20)
        self.start_button = ttk.Button(controls, text='▶  Начать обработку', style='Primary.TButton', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(controls, text='Остановить', command=self.request_stop, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        self.status = ttk.Label(controls, text='●  Готов к работе', foreground='#9299ad')
        self.status.pack(side='right')
        journal_header = ttk.Frame(body)
        journal_header.pack(fill='x', pady=(0, 10))
        ttk.Label(journal_header, text='Журнал обработки', font=('Segoe UI', 11, 'bold')).pack(side='left')
        ttk.Label(journal_header, text='Субтитры + баннер автоматически', foreground='#9299ad', font=('Segoe UI', 9)).pack(side='right')
        journal = ttk.Frame(body)
        journal.pack(fill='both', expand=True)
        self.log = tk.Text(journal, bg='#171920', fg='#c9cede', relief='flat', borderwidth=0,
                           font=('Consolas', 10), padx=18, pady=16, wrap='word', state='disabled',
                           insertbackground='white', selectbackground='#51468b')
        scroll = ttk.Scrollbar(journal, command=self.log.yview)
        scroll.pack(side='right', fill='y')
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(fill='both', expand=True)
        self.log.tag_configure('error', foreground='#ff8f9f')
        self.log.tag_configure('success', foreground='#73dcb1')
        ttk.Label(body, text='Исходники удаляются только после сохранения готовых роликов.',
                  foreground='#9299ad', font=('Segoe UI', 9)).pack(anchor='w', pady=(14, 0))
        try:
            import ctypes
            root.update_idletasks()
            handle = ctypes.windll.user32.GetParent(root.winfo_id())
            enabled = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(enabled), 4)
        except (AttributeError, OSError):
            pass
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.closing = False
        self.append('Выберите длину части, положите один баннер и нажмите «Запустить».')
        root.after(150, self.poll)

    def choose_color(self, key):
        color = colorchooser.askcolor(self.colors[key], parent=self.root, title='Цвет субтитров')[1]
        if color:
            self.colors[key] = color.upper()
            for name, button in self.color_buttons:
                if name == key:
                    rgb = tuple(int(color[i:i+2], 16) for i in (1, 3, 5))
                    button.configure(bg=color, fg='#111111' if sum(rgb) > 380 else '#ffffff')

    def show_help(self):
        if getattr(self, 'help_window', None) is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            return
        window = tk.Toplevel(self.root)
        self.help_window = window
        window.title('Как пользоваться · BannerCut')
        window.geometry('690x620')
        window.minsize(550, 450)
        window.configure(bg='#101116')
        window.transient(self.root)
        frame = ttk.Frame(window, padding=24)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Как всё устроено', font=('Segoe UI', 21, 'bold')).pack(anchor='w', pady=(0, 16))
        content = ttk.Frame(frame)
        content.pack(fill='both', expand=True)
        text = tk.Text(content, bg='#171920', fg='#c9cede', relief='flat', borderwidth=0,
                       font=('Segoe UI', 11), wrap='word', padx=18, pady=16)
        scroll = ttk.Scrollbar(content, command=text.yview)
        scroll.pack(side='right', fill='y')
        text.configure(yscrollcommand=scroll.set)
        text.pack(fill='both', expand=True)
        text.insert('1.0', (bot.ROOT / 'GUIDE.txt').read_text(encoding='utf-8'))
        text.configure(state='disabled')
        ttk.Button(frame, text='Понятно', command=window.destroy).pack(anchor='e', pady=(16, 0))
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
        (bot.ROOT / 'settings.json').write_text(json.dumps({'clip_seconds': seconds, 'mode': mode, **self.colors}), encoding='utf-8')
        self.active_options = (mode, self.colors['text_color'], self.colors['outline_color'])
        self.mode_select.configure(state='disabled')
        for _, button in self.color_buttons:
            button.configure(state='disabled')
        self.stop.clear()
        self.start_button.configure(state='disabled')
        self.spin.configure(state='disabled')
        self.stop_button.configure(state='normal')
        self.status.configure(text='●  Обработка', foreground='#73dcb1')
        self.worker = threading.Thread(target=self.run, args=(seconds,), daemon=True)
        self.worker.start()

    def run(self, seconds):
        stdout, stderr = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = self
        try:
            bot.main(self.stop, seconds, *self.active_options)
        except Exception:
            self.write(traceback.format_exc())
        finally:
            sys.stdout, sys.stderr = stdout, stderr

    def request_stop(self):
        self.stop.set()
        self.stop_button.configure(state='disabled')
        self.status.configure(text='Завершение задачи…', foreground='#edc77b')
        self.append('Остановка после текущей задачи — исходные файлы будут сохранены.')

    def poll(self):
        while not self.messages.empty():
            self.append(self.messages.get_nowait())
        if self.worker is not None and not self.worker.is_alive():
            self.worker = None
            self.mode_select.configure(state='readonly')
            for _, button in self.color_buttons:
                button.configure(state='normal')
            self.start_button.configure(state='normal')
            self.spin.configure(state='normal')
            self.stop_button.configure(state='disabled')
            self.status.configure(text='●  Остановлен', foreground='#9299ad')
            if self.closing:
                self.root.destroy()
                return
        self.root.after(150, self.poll)

    def close(self):
        if self.worker and self.worker.is_alive():
            self.closing = True
            self.request_stop()
        else:
            self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
