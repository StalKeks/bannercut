import json
import queue
import subprocess
from tkinter import TclError
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import customtkinter as ctk
from PIL import Image
import bot
from platform_utils import open_path
from ui import Button, FONT


class QueueView(ctk.CTkScrollableFrame):
    def __init__(self,parent,app):
        super().__init__(parent,height=30,fg_color='#12151b',corner_radius=12)
        self.app=app;self.signature=None;self.stage='';self.limit=40
        self.results=queue.Queue();self.pool=ThreadPoolExecutor(max_workers=2)
        self.photos={};self.labels={};self.generation=0
        self.refresh_job=self.after(200,self.refresh)

    def set_stage(self,stage):self.stage=stage

    def refresh(self):
        if not self.winfo_exists():return
        try:
            rows=[]
            state_path=bot.ROOT/'queue.json'
            state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
            errors=state.get('errors',[])
            processed_path=bot.ROOT/'processed.json'
            processed=json.loads(processed_path.read_text(encoding='utf-8')) if processed_path.exists() else {}
            covered={bot.result_path(p.name).name for p in (bot.ROOT/'input').iterdir() if p.name in processed and bot.result_path(p.name).exists()}
            for folder in ('input','long_input','output'):
                for path in (bot.ROOT/folder).iterdir():
                    if path.name.endswith('.partial.mp4'):continue
                    if path.suffix.lower() not in bot.VIDEO and not bot.segments.is_segment(path):continue
                    if folder=='output' and path.name in covered:continue
                    status='Готово' if folder=='output' or folder=='input' and path.name in processed and bot.result_path(path.name).exists() else 'Ожидает'
                    if any(error.startswith(path.name+':') for error in errors):status='Ошибка'
                    if self.app.worker and self.app.worker.is_alive() and state.get('current')==path.name:status=next((label for prefix,label in [('Распознавание','Речь → текст'),('Рендер','Экспорт'),('Проверка','Проверка')] if self.stage.startswith(prefix)),'Обработка')
                    rows.append((path,status))
            rows.sort(key=lambda row:(row[1]=='Готово',row[0].name.casefold()))
            signature=tuple((str(p),status) for p,status in rows[:self.limit])+(len(rows),)
            if signature!=self.signature:
                self.signature=signature;self.generation+=1
                for child in self.winfo_children():child.destroy()
                self.labels={};self.photos={}
                if not rows:ctk.CTkLabel(self,text='Добавьте видео — здесь появится очередь',text_color='#91939b').pack(pady=24)
                for path,status in rows[:self.limit]:
                    card=ctk.CTkFrame(self,fg_color='#1e2028',corner_radius=12);card.pack(fill='x',pady=4,padx=4)
                    cover=ctk.CTkLabel(card,text='▶',width=64,height=50);cover.pack(side='left',padx=10,pady=8)
                    self.labels[str(path)]=cover
                    text=ctk.CTkFrame(card,fg_color='transparent');text.pack(side='left',fill='x',expand=True,pady=8)
                    title=path.name.removesuffix('.clip.json')
                    ctk.CTkLabel(text,text=title if len(title)<42 else title[:39]+'…',anchor='w',font=(FONT,11,'bold')).pack(fill='x')
                    ctk.CTkLabel(text,text=status,text_color='#ff8f9f' if status=='Ошибка' else '#73dcb1' if status=='Готово' else '#a99acb',anchor='w',font=(FONT,10)).pack(fill='x')
                    if status=='Ошибка' and path.parent.name=='input':
                        Button(card,text='Повторить',width=90,height=32,command=lambda p=path:self.app.retry_video(p)).pack(side='right',padx=10)
                    elif status=='Готово' or not bot.segments.is_segment(path):
                        target=bot.result_path(path.name) if path.parent.name=='input' and status=='Готово' else path
                        Button(card,text='Открыть',width=80,height=32,command=lambda p=target:open_path(p)).pack(side='right',padx=10)
                    self.pool.submit(self.thumbnail,path,self.generation)
                if len(rows)>self.limit:Button(self,text=f'Показать ещё · всего {len(rows)}',command=self.more).pack(pady=8)
            while not self.results.empty():
                generation,name,image=self.results.get()
                if generation!=self.generation or name not in self.labels:continue
                photo=ctk.CTkImage(image,size=image.size);self.photos[name]=photo
                self.labels[name].configure(image=photo,text='')
        except (OSError,ValueError):pass
        self.refresh_job=self.after(1500,self.refresh)

    def more(self):self.limit+=40;self.signature=None

    def destroy(self):
        try:self.after_cancel(self.refresh_job)
        except TclError:pass
        self.pool.shutdown(wait=False,cancel_futures=True)
        super().destroy()

    def thumbnail(self,path,generation):
        if generation!=self.generation:return
        try:
            result=subprocess.run([bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error',*bot.segments.input_args(path),'-frames:v','1','-vf','scale=64:50:force_original_aspect_ratio=decrease','-an','-f','image2pipe','-vcodec','png','-'],capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode:return
            image=Image.open(BytesIO(result.stdout)).convert('RGB');image.load()
            self.results.put((generation,str(path),image))
        except (OSError,subprocess.TimeoutExpired,ValueError):pass
