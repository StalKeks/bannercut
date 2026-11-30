"""Probe actual hardware encoding, and keep a CPU path for every export."""
import functools
import subprocess
import sys
import imageio_ffmpeg

CPU=['-c:v','libx264','-crf','20','-preset','fast']

@functools.lru_cache(maxsize=1)
def hardware():
    candidates=[('h264_videotoolbox',['-b:v','6M'])] if sys.platform=='darwin' else [
        ('h264_nvenc',['-cq','20','-preset','p4']),('h264_qsv',['-global_quality','20']),('h264_amf',['-quality','balanced','-b:v','6M'])]
    for codec,options in candidates:
        args=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-f','lavfi','-i','color=s=128x128:d=0.1','-c:v',codec,*options,'-f','null','-']
        try:
            result=subprocess.run(args,capture_output=True,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if not result.returncode:return ['-c:v',codec,*options]
        except (OSError,subprocess.TimeoutExpired):pass
    return CPU

def arguments(options):
    return hardware() if options.get('encoder','auto')=='auto' else CPU

def cpu_fallback(args):
    args=list(args);index=args.index('-c:v');end=args.index('-pix_fmt',index)
    return args[:index]+CPU+args[end:]
