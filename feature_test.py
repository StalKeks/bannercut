import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path
from PIL import Image
import bot

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory).resolve()
    source=Path(__file__).with_name('platform_utils.py').read_text(encoding='utf-8')
    module_path=root/'platform_utils.py';module_path.write_text(source,encoding='utf-8')
    first=root/'projects/first';second=root/'projects/second'
    for path in (first,second):
        path.mkdir(parents=True);(path/'project.json').write_text(json.dumps({'name':path.name}),encoding='utf-8')
    def load():
        spec=importlib.util.spec_from_file_location('isolated_platform',module_path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
    selection=root/'.active_project.json'
    selection.write_text(json.dumps({'path':str(first)}),encoding='utf-8');assert load().ROOT==first
    selection.write_text(json.dumps({'path':str(second)}),encoding='utf-8');assert load().ROOT==second
    selection.write_text(json.dumps({'path':str(root.parent)}),encoding='utf-8');assert load().ROOT==root
    f=bot.imageio_ffmpeg.get_ffmpeg_exe()
    for name,size,color in [('video','360x640','blue'),('banner','900x300','red')]:
        subprocess.run([f,'-v','error','-y','-f','lavfi','-i',f'color={color}:s={size}:d=1',str(root/(name+'.mp4'))],check=True)
    result=subprocess.run(bot.command(root/'video.mp4',root/'banner.mp4',root/'out.mp4',options={'banner_size':70,'banner_x':.8,'banner_y':.7}),capture_output=True)
    assert result.returncode==0,result.stderr
    subprocess.run([f,'-v','error','-y','-ss','0.8','-i',str(root/'out.mp4'),'-frames:v','1',str(root/'frame.png')],check=True)
    image=Image.open(root/'frame.png').convert('RGB')
    pixels=[(x,y) for y in range(image.height) for x in range(image.width) if (lambda c:c[0]>180 and c[2]<80)(image.getpixel((x,y)))]
    assert pixels
    assert abs(min(x for x,y in pixels)-86)<4
    assert abs(min(y for x,y in pixels)-389)<4
print('PASS isolated project selection and exact normalized banner placement')
