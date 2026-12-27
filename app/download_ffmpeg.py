"""Stage the Windows x64 FFmpeg Essentials build outside the active installation."""
import sys
from pathlib import Path

from dependency_check import _version
from download_archive import extract_verified

BUILD = 'ffmpeg-9.1-essentials_build'
URL = f'https://www.gyan.dev/ffmpeg/builds/packages/{BUILD}.zip'
SHA256 = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
SIZE = 119467219
TOOLS = ('ffmpeg', 'ffprobe')


def download(folder):
    folder.mkdir()
    members = [f'{BUILD}/bin/{name}.exe' for name in TOOLS] + [f'{BUILD}/LICENSE']
    extract_verified(folder, URL, SHA256, SIZE, members)
    for name in TOOLS:
        if _version(name, folder / (name + '.exe')):
            raise RuntimeError('FFmpeg verification failed')


if __name__ == '__main__':
    download(Path(sys.argv[1]) / 'ffmpeg')
