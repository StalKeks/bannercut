"""Run with a Tk root (also from the packaged application's self-test)."""
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import customtkinter as ctk
from PIL import Image
import bot,gameplay,ranges,player,studio_tools
import subtitle_editor

def run(root):
    def walk(widget):
        yield widget
        for child in widget.winfo_children():yield from walk(child)
    def pump(until,timeout=15):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            root.update()
            if until():return
            time.sleep(.015)
        raise AssertionError('GUI operation did not complete')
    with tempfile.TemporaryDirectory() as directory,patch.object(bot,'ROOT',Path(directory)),patch.object(ranges,'ROOT',Path(directory)),patch.object(gameplay,'BASE_ROOT',Path(directory)),patch.dict(os.environ,{'SDL_AUDIODRIVER':'dummy'}):
        folder=Path(directory);(folder/'banner').mkdir()
        source=folder/'source.mp4';Image.new('RGB',(90,30),'red').save(folder/'banner/ad.png')
        subprocess.run([bot.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','lavfi','-i','testsrc2=s=160x240:d=3','-f','lavfi','-i','sine=duration=3',str(source)],check=True)
        app=SimpleNamespace(root=root,options={**studio_tools.DEFAULTS,'gameplay':True,'subtitles_enabled':False,'encoder':'cpu'},colors={'text_color':'#FFFFFF','outline_color':'#000000'},tool_worker=None,preview_key=None,draw_preview=lambda:None)
        app.is_busy=lambda:app.tool_worker is not None and app.tool_worker.is_alive()
        player.open_player(app,source);window=app.player_window
        buttons={w.cget('text'):w for w in walk(window) if isinstance(w,ctk.CTkButton)}
        status=next(w for w in walk(window) if isinstance(w,ctk.CTkLabel) and w.cget('text').startswith('Исходник со звуком'))
        preview=next(value for key,value in buttons.items() if 'Проверить оформление' in key)
        with patch.object(gameplay,'generate',wraps=gameplay.generate) as generate:
            for attempt in range(2):
                preview.invoke()
                pump(lambda:not app.is_busy() and not status.cget('text').startswith('Собираю'),timeout=60)
                assert status.cget('text').startswith('Готовое оформление'),status.cget('text')
                assert generate.call_count==attempt+1,'Preview generated its animation twice'
        rotation=json.loads((folder/'game_rotation.json').read_text(encoding='utf-8'))
        assert not rotation['assignments'] and len(rotation['deck'])==30,'Preview consumed the shuffle'
        # Metadata writes must be blocked even if a player window was already open.
        app.is_busy=lambda:True
        with patch('player.messagebox.showinfo') as message:
            buttons['Применить отрезок'].invoke();assert message.called
        assert not (folder/'ranges.json').exists()
        app.is_busy=lambda:False
        buttons['Исходник'].invoke()
        play=buttons['Ⅱ Пауза']
        pump(lambda:play.cget('text')=='▶ Играть',timeout=6)
        play.invoke()
        position=next(w for w in walk(window) if isinstance(w,ctk.CTkLabel) and ' / 00:00:03' in w.cget('text'))
        pump(lambda:position.cget('text').startswith('00:00:00'),timeout=3)
        window.close_player();root.update()
        ranges.save(source,1,3,3)
        with patch('subtitle_editor.filedialog.askopenfilename',return_value=str(source)),patch('captions.transcribe_words',return_value=[(.5,.8,'word')]):
            subtitle_editor.open_editor(app)
            def listen_button():return next((w for w in walk(app.editor_window) if isinstance(w,ctk.CTkButton) and w.cget('text')=='▶ Слушать'),None)
            pump(lambda:listen_button() is not None)
            with patch('subtitle_editor.subprocess.run',return_value=SimpleNamespace(returncode=0)) as audio,patch('subtitle_editor.open_path'):
                listen_button().invoke();pump(lambda:audio.called)
                args=audio.call_args.args[0];assert abs(float(args[args.index('-ss')+1])-1.5)<.001
                for _ in range(15):root.update();time.sleep(.01)
            app.editor_window.destroy()
        rotation_before=(folder/'game_rotation.json').read_bytes()
        viewer=gameplay.catalog(app)
        assert len(viewer.cards)==30
        assert gameplay.catalog(app) is viewer
        first_frame=viewer.photo.cget('light_image').tobytes()
        pump(lambda:viewer.simulation.time>.15)
        assert viewer.photo.cget('light_image').tobytes()!=first_frame
        viewer.toggle();paused_time=viewer.simulation.time
        for _ in range(10):root.update();time.sleep(.02)
        assert viewer.simulation.time==paused_time
        for i,card in enumerate(viewer.cards):
            card.invoke();assert viewer.variant==i and viewer.simulation.variant==i
        seed=viewer.seeds[29];viewer.restart();assert viewer.variant==29 and viewer.seeds[29]!=seed
        assert (folder/'game_rotation.json').read_bytes()==rotation_before
        timer=viewer.timer;viewer.close();root.update()
        assert viewer.closed and timer not in root.tk.call('after','info')

    print('PASS native previews, replay, range guards and live catalog playback for all 30 scenes')
