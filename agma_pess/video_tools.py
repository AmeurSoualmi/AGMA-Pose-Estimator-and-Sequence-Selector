"""Finding ffmpeg and cutting sequences out of a video."""
import os
import shutil
import subprocess
import sys

# On Windows, keep ffmpeg from opening a console window over the app.
_NO_WINDOW = 0x08000000 if sys.platform == 'win32' else 0


def find_ffmpeg():
    """Path of an ffmpeg executable, or None.

    Looks, in order, at: the AGMA_FFMPEG environment variable, the copy from the
    imageio-ffmpeg package (shipped with the app), and the PATH.
    """
    candidates = [os.environ.get('AGMA_FFMPEG')]
    try:
        import imageio_ffmpeg
        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    candidates.append(shutil.which('ffmpeg'))
    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def seconds_to_ffmpeg_time(seconds):
    """Time in seconds to ffmpeg's HH:MM:SS.mmm format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02}:{minutes:02}:{secs:06.3f}"


def cut_sequence(ffmpeg, video_path, start, duration, output_path, reencode=True, crf=18):
    """Write `duration` seconds of the video starting at `start` seconds to output_path.

    reencode=True gives a cut that starts exactly at `start` (H.264, visually lossless at
    crf 18). reencode=False copies the streams, which is instant but can only start at a
    keyframe, so the sequence may start up to a few seconds early.
    """
    cmd = [ffmpeg, '-y', '-loglevel', 'error',
           '-ss', seconds_to_ffmpeg_time(start), '-i', video_path, '-t', str(duration)]
    if reencode:
        cmd += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(crf), '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-movflags', '+faststart']
    else:
        cmd += ['-c', 'copy']
    cmd.append(output_path)
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace',
                            creationflags=_NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError(f'ffmpeg could not cut {os.path.basename(output_path)}:\n{result.stderr.strip()[-800:]}')
