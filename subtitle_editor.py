import queue
import threading
import subprocess
import time
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk
import captions
import bot
from platform_utils import open_path
from ui import Button, FONT


def group_words(words):
    return [(group[0][0],group[-1][1],' '.join(w[2] for w in group)) for offset in range(0,len(words),3) if (group:=words[offset:offset+3])]


def edited_words(groups,texts,original=None):
    result=[]
    for group_index,((start,end,_),text) in enumerate(zip(groups,texts)):
        tokens=text.split()
        previous=original[group_index*3:group_index*3+3] if original is not None else []
        if previous and len(tokens)==len(previous):
            result.extend((a,b,word) for (a,b,_),word in zip(previous,tokens))
            continue
        for index,word in enumerate(tokens):
            a=start+(end-start)*index/len(tokens);b=start+(end-start)*(index+1)/len(tokens)
            result.append((a,b,word))
    return result


def open_editor(app):
    if getattr(app,'editor_window',None) is not None and app.editor_window.winfo_exists():
        app.editor_window.lift();return
    if app.is_busy():messagebox.showinfo('Субтитры','Дождитесь окончания текущей задачи.');return
    path=filedialog.askopenfilename(title='Видео для исправления субтитров',initialdir=str(captions.ROOT/'input'),filetypes=[('Видео и задания','*.mp4 *.mov *.mkv *.webm *.clip.json')])
    if not path:return
    window=ctk.CTkToplevel(app.root);app.editor_window=window;window.title('Редактор субтитров');window.geometry('900x700');window.configure(fg_color='#0e1014')
    ctk.CTkLabel(window,text='Исправляй слова, а не таймкоды',font=(FONT,22,'bold')).pack(pady=(18,4))
    status=ctk.CTkLabel(window,text='Распознавание речи…');status.pack()
    ctk.CTkLabel(window,text='Время защищено. Новые слова автоматически размещаются внутри фрагмента.',text_color='#91939b').pack(pady=8)
    body=ctk.CTkScrollableFrame(window,fg_color='#12151b');body.pack(fill='both',expand=True,padx=20,pady=10)
    navigation=ctk.CTkFrame(window,fg_color='transparent');navigation.pack(fill='x',padx=20,pady=8)
    data={'groups':[],'texts':[],'words':[],'page':0,'entries':[]}
    results=queue.Queue();cancel=threading.Event();app.tool_stop=cancel
    def close_editor():cancel.set();window.destroy()
    window.protocol('WM_DELETE_WINDOW',close_editor)

    def sync():
        for index,entry in data['entries']:data['texts'][index]=entry.get()

    def listen(start,end):
        def work():
            try:
                folder=bot.ROOT/'previews';folder.mkdir(exist_ok=True)
                target=folder/f'fragment-{time.time_ns()}.wav'
                result=subprocess.run([bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y',*bot.segments.input_args(path,offset=start),'-t',str(end-start),'-vn',str(target)],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=30)
                if result.returncode:raise ValueError(result.stderr.decode('utf-8',errors='replace')[-300:])
                results.put(('audio',target))
            except Exception as error:results.put(('error',str(error)))
        threading.Thread(target=work,daemon=True).start()

    def render(page):
        sync();data['page']=page;data['entries']=[]
        for child in body.winfo_children():child.destroy()
        first=page*40
        for index in range(first,min(first+40,len(data['groups']))):
            start,end,_=data['groups'][index]
            row=ctk.CTkFrame(body,fg_color='#1e2028',corner_radius=12);row.pack(fill='x',pady=4,padx=4)
            ctk.CTkLabel(row,text=f'{start:.1f}–{end:.1f} с',width=105,text_color='#91939b').pack(side='left',padx=10)
            entry=ctk.CTkEntry(row,height=38,border_width=0,fg_color='#292b33');entry.pack(side='left',fill='x',expand=True,pady=10);entry.insert(0,data['texts'][index]);data['entries'].append((index,entry))
            Button(row,text='▶ Слушать',width=105,height=34,command=lambda a=start,b=end:listen(a,b)).pack(side='right',padx=10)
        status.configure(text=f'Фрагменты {first+1 if data["groups"] else 0}–{min(first+40,len(data["groups"]))} из {len(data["groups"])}')
        previous.configure(state='normal' if page else 'disabled')
        following.configure(state='normal' if first+40<len(data['groups']) else 'disabled')

    def save():
        if app.is_busy():messagebox.showinfo('Субтитры','Дождитесь окончания текущей задачи.');return
        sync();words=edited_words(data['groups'],data['texts'],data['words'])
        try:captions.save_edits(path,'\n'.join(f'{a:.6f} {b:.6f} {word}' for a,b,word in words))
        except (ValueError,OSError) as error:messagebox.showerror('Субтитры',str(error),parent=window);return
        status.configure(text='Исправления сохранены и будут использованы при следующем экспорте.')
    previous=Button(navigation,text='← Назад',state='disabled',command=lambda:render(data['page']-1));previous.pack(side='left')
    following=Button(navigation,text='Дальше →',state='disabled',command=lambda:render(data['page']+1));following.pack(side='left',padx=8)
    save_button=Button(navigation,text='Сохранить исправления',state='disabled',command=save);save_button.pack(side='right')
    def work():
        try:
            from platform_utils import processing_lock
            with processing_lock(bot.ROOT):results.put(('words',captions.transcribe_words(path,stop=cancel)))
        except Exception as error:results.put(('error',str(error)))
    app.tool_worker=threading.Thread(target=work,daemon=True);app.tool_worker.start()
    def poll():
        if not window.winfo_exists():return
        while not results.empty():
            kind,value=results.get()
            if kind=='error':status.configure(text='Ошибка: '+value)
            elif kind=='audio':open_path(value)
            else:
                data['words']=value;data['groups']=group_words(value);data['texts']=[g[2] for g in data['groups']];render(0);save_button.configure(state='normal')
        window.after(150,poll)
    poll()
