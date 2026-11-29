import queue
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
import captions
from ui import Button


def open_editor(app):
    if app.is_busy():
        messagebox.showinfo('Субтитры','Дождитесь окончания текущей задачи.');return
    path=filedialog.askopenfilename(title='Короткое видео для субтитров',initialdir=str(captions.ROOT/'input'),filetypes=[('Видео','*.mp4 *.mov *.mkv *.webm')])
    if not path:return
    window=ctk.CTkToplevel(app.root);window.title('Редактор субтитров');window.geometry('800x660')
    ctk.CTkLabel(window,text='Исправьте слова до экспорта',font=('Segoe UI',20,'bold')).pack(pady=16)
    status=ctk.CTkLabel(window,text='Распознавание речи…');status.pack()
    ctk.CTkLabel(window,text='Одна строка: начало  конец  слово. Время — в секундах с точкой.').pack(pady=8)
    text=ctk.CTkTextbox(window,font=('Consolas',14));text.pack(fill='both',expand=True,padx=20,pady=10)
    text.configure(state='disabled')
    def save():
        try:captions.save_edits(path,text.get('1.0','end'))
        except (ValueError,OSError) as error:messagebox.showerror('Субтитры',str(error),parent=window);return
        status.configure(text='Сохранено. Выберите это видео в input и запустите обработку.')
    button=Button(window,text='Сохранить исправления',command=save,state='disabled');button.pack(pady=16)
    results=queue.Queue()
    cancel=threading.Event()
    app.tool_stop=cancel
    def close_editor():
        cancel.set()
        window.destroy()
    window.protocol('WM_DELETE_WINDOW',close_editor)
    def work():
        try:results.put((captions.transcribe_words(path,stop=cancel),None))
        except Exception as error:results.put((None,str(error)))
    app.tool_worker=threading.Thread(target=work,daemon=True);app.tool_worker.start()
    def poll():
        if not window.winfo_exists():return
        if results.empty():window.after(150,poll);return
        words,error=results.get()
        if error:status.configure(text='Ошибка: '+error);return
        text.configure(state='normal');text.insert('1.0','\n'.join(f'{start:.3f} {end:.3f} {word}' for start,end,word in words))
        status.configure(text='Исправьте текст и сохраните. Изменения учитываются при следующем экспорте.')
        button.configure(state='normal')
    poll()
