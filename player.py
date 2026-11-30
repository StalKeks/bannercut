"""Native synchronized audio/video playback with a source range selector."""
import queue
import tempfile
import threading
import time
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image
from ffpyplayer.player import MediaPlayer
from ui import Button,FONT
import bot
import ranges

def clock(value):
    value=max(0,int(value));return f'{value//3600:02}:{value//60%60:02}:{value%60:02}'

def open_player(app,source):
    if app.is_busy():messagebox.showinfo('Проигрыватель','Дождитесь окончания текущей задачи.');return
    existing=getattr(app,'player_window',None)
    if existing is not None and existing.winfo_exists():existing.lift();return
    if source is None or not Path(source).is_file():
        messagebox.showinfo('Проигрыватель','Сначала добавьте и выберите видео.');return
    try:source=Path(source);duration=bot.info(source,False)[0];selected=ranges.get(source)
    except (OSError,ValueError) as error:messagebox.showerror('Проигрыватель',str(error));return
    window=ctk.CTkToplevel(app.root);app.player_window=window;window.title('Просмотр и отрезок · BannerCut');window.geometry('900x800');window.minsize(700,650);window.configure(fg_color='#0e1014')
    window.grid_columnconfigure(0,weight=1);window.grid_rowconfigure(1,weight=1)
    start=selected['start'] if selected else 0;end=selected['end'] if selected else duration
    ctk.CTkLabel(window,text=source.name,font=(FONT,16,'bold'),wraplength=800).grid(row=0,column=0,padx=24,pady=(18,8))
    image=ctk.CTkLabel(window,text='Открываю видео…',fg_color='#08090c');image.grid(row=1,column=0,sticky='nsew',padx=24,pady=8)
    timeline=ctk.CTkSlider(window,from_=0,to=duration);timeline.grid(row=2,column=0,sticky='ew',padx=28,pady=8);timeline.set(0)
    controls=ctk.CTkFrame(window,fg_color='transparent');controls.grid(row=3,column=0,sticky='ew',padx=24,pady=8)
    position=ctk.CTkLabel(controls,text='00:00:00 / '+clock(duration));position.pack(side='right')
    state={'player':None,'paused':False,'pts':0.,'preview':False,'seeking':False,'job':None,'closing':False,'ended':False}
    workspace=tempfile.TemporaryDirectory();results=queue.Queue();stop=threading.Event()
    def load(path,preview=False):
        if state['player'] is not None:state['player'].close_player()
        state['player']=MediaPlayer(str(path),ff_opts={'out_fmt':'rgb24','sn':True},lib_opts={'threads':'2'})
        state['paused']=False;state['preview']=preview;state['pts']=0;state['seeking']=False;state['ended']=False
        timeline.configure(to=bot.info(path,False)[0]);timeline.set(0);play.configure(text='Ⅱ Пауза')
    def toggle():
        if state['paused'] and state['ended']:seek(0)
        state['paused']=not state['paused'];state['player'].set_pause(state['paused']);play.configure(text='▶ Играть' if state['paused'] else 'Ⅱ Пауза')
    play=Button(controls,text='Ⅱ Пауза',width=110,command=toggle);play.pack(side='left',padx=(0,8))
    Button(controls,text='Исходник',width=110,command=lambda:load(source)).pack(side='left')
    def seek(value):
        value=max(0,min(float(value),max(0,float(timeline.cget('to'))-.05)))
        state['player'].seek(value,relative=False,accurate=True);state['pts']=value;state['target']=value;state['ended']=False
        state['player'].set_pause(False);state['seeking']=True;state['seek_deadline']=time.monotonic()+2
    timeline.configure(command=seek)
    trim=ctk.CTkFrame(window,fg_color='#191d25',corner_radius=16);trim.grid(row=4,column=0,sticky='ew',padx=24,pady=8)
    trim_label=ctk.CTkLabel(trim,text='');trim_label.pack(pady=(10,4))
    def describe():trim_label.configure(text=f'Обрабатывать: {clock(start)} — {clock(end)}   ·   {end-start:.1f} с')
    row=ctk.CTkFrame(trim,fg_color='transparent');row.pack(pady=(0,8))
    def mark(which):
        nonlocal start,end
        if state['preview']:messagebox.showinfo('Отрезок','Переключитесь на исходник.');return
        if which=='start':start=min(state['pts'],end-.05)
        else:end=max(state['pts'],start+.05)
        describe()
    Button(row,text='[ Начало здесь',command=lambda:mark('start')).pack(side='left',padx=4)
    Button(row,text='Конец здесь ]',command=lambda:mark('end')).pack(side='left',padx=4)
    def reset():
        nonlocal start,end
        start=0;end=duration;describe()
    Button(row,text='Всё видео',command=reset,width=100).pack(side='left',padx=4)
    def save():
        if app.is_busy():messagebox.showinfo('Отрезок','Дождитесь окончания текущей задачи.');return
        try:ranges.save(source,start,end,duration)
        except (OSError,ValueError) as error:messagebox.showerror('Отрезок',str(error));return
        app.preview_key=None;app.draw_preview();status.configure(text='Отрезок сохранён для этого файла. Полный исходник будет сохранён.')
    Button(trim,text='Применить отрезок',command=save,fg_color='#4566d5').pack(pady=(0,8))
    describe()
    status=ctk.CTkLabel(window,text='Исходник со звуком · оформление можно проверить отдельным фрагментом',wraplength=800,text_color='#91939b');status.grid(row=5,column=0,padx=24,pady=4)
    def preview():
        if app.is_busy():return
        state['player'].set_pause(True);state['paused']=True;play.configure(text='▶ Играть')
        options=dict(app.options);colors=dict(app.colors)
        ads=[p for p in (bot.ROOT/'banner').iterdir() if p.is_file() and p.suffix.lower() in bot.VIDEO|bot.IMAGE]
        if len(ads)!=1:messagebox.showerror('Предпросмотр','Добавьте один баннер.');return
        preview_start,preview_end=start,end
        status.configure(text='Собираю фрагмент с реальным оформлением…');preview_button.configure(state='disabled');stop.clear();app.tool_stop=stop
        def work():
            try:
                folder=Path(tempfile.mkdtemp(dir=workspace.name));sample=folder/'sample.mp4';output=folder/'preview.mp4'
                args=[bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-ss',str(preview_start),'-i',str(source),'-t',str(min(8,preview_end-preview_start)),'-vf','scale=trunc(iw*sar/2)*2:trunc(ih/2)*2,setsar=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(sample)]
                result=bot.render(args,8,lambda value:None,stop)
                if result.returncode:raise ValueError(result.stderr)
                captions=None
                if options.get('gameplay'):
                    import gameplay
                    variant,seed=gameplay.peek(bot.ROOT,repr((source.name,(source.stat().st_size,source.stat().st_mtime_ns))))
                    game=folder/'game.mp4';gameplay.generate(game,bot.info(sample)[0],variant,seed,stop);options['_game_path']=str(game)
                if options.get('subtitles_enabled',True) and bot.info(sample)[1]:
                    from captions import generate,transcript_path,load_transcript,write_ass
                    cache=transcript_path(source);selection=ranges.get(source);origin=selection['start'] if selection else 0
                    cache_end=selection['end'] if selection else duration
                    captions=folder/'text.ass'
                    if cache.exists() and preview_start>=origin and min(preview_end,preview_start+8)<=cache_end:
                        shift=preview_start-origin;length=bot.info(sample)[0]
                        words=[(max(0,a-shift),min(length,b-shift),word) for a,b,word in load_transcript(cache)['words'] if b>shift and a<shift+length]
                        write_ass(words,captions,colors['text_color'],colors['outline_color'],options)
                    else:generate(sample,captions,colors['text_color'],colors['outline_color'],options,stop)
                ad_duration=bot.info(ads[0],False)[0] if ads[0].suffix.lower() in bot.VIDEO else 5
                result=bot.render_export(bot.command(sample,ads[0],output,captions,options),bot.info(sample)[0]+ad_duration,lambda value:None,stop)
                if result.returncode or stop.is_set():raise ValueError('Предпросмотр отменён' if stop.is_set() else result.stderr)
                results.put((output,None))
            except Exception as error:results.put((None,str(error)))
        state['job']=threading.Thread(target=work,daemon=True);app.tool_worker=state['job'];state['job'].start()
    preview_button=Button(window,text='▶ Проверить оформление · 8 секунд + реклама',command=preview);preview_button.grid(row=6,column=0,sticky='ew',padx=24,pady=(6,18))
    def close():
        state['closing']=True;stop.set()
        if state.get('tick_job'):window.after_cancel(state.pop('tick_job'))
        if state['player'] is not None:state['player'].close_player();state['player']=None
        if state['job'] is not None and state['job'].is_alive():window.after(100,close);return
        workspace.cleanup();window.destroy()
    window.close_player=close
    window.protocol('WM_DELETE_WINDOW',close)
    def tick():
        if not window.winfo_exists() or state['closing']:return
        if not results.empty():
            path,error=results.get();preview_button.configure(state='normal');status.configure(text=error or 'Готовое оформление · со звуком, субтитрами и рекламной паузой')
            if path:load(path,True)
        delay=30
        try:
            frame,value=state['player'].get_frame()
            if value=='eof' and (not state['seeking'] or time.monotonic()>state.get('seek_deadline',0)):
                state['ended']=True;state['seeking']=False;state['paused']=True;state['player'].set_pause(True);play.configure(text='▶ Играть')
            if frame:
                picture,pts=frame;state['pts']=pts
                size=picture.get_size();pil=Image.frombytes('RGB',size,bytes(picture.to_bytearray()[0]));pil.thumbnail((max(100,image.winfo_width()-8),max(100,image.winfo_height()-8)))
                image.photo=ctk.CTkImage(pil,size=pil.size);image.configure(image=image.photo,text='')
                timeline.set(pts);position.configure(text=clock(pts)+' / '+clock(timeline.cget('to')))
                if state['seeking'] and abs(pts-state.get('target',pts))<.15:
                    state['seeking']=False;state['player'].set_pause(state['paused'])
                if isinstance(value,(float,int)):delay=max(5,min(100,round(value*1000)))
        except Exception as error:status.configure(text='Проигрыватель: '+str(error))
        state['tick_job']=window.after(delay,tick)
    load(source);state['tick_job']=window.after(30,tick)


def self_test():
    import subprocess,time
    with tempfile.TemporaryDirectory() as directory:
        video=Path(directory)/'test.mp4'
        subprocess.run([bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','lavfi','-i','color=s=64x96:d=1',str(video)],check=True)
        media=MediaPlayer(str(video),ff_opts={'an':True,'out_fmt':'rgb24'},lib_opts={'threads':'1'})
        try:
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                frame,value=media.get_frame()
                if frame:
                    assert frame[0].get_size()==(64,96)
                    media.seek(.5,relative=False);media.set_pause(True);return
                time.sleep(.01)
            raise AssertionError('Native player did not decode a video frame')
        finally:media.close_player()
