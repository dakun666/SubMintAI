"""Local dependency checks for the desktop app. No login, network, or model loading."""
import ctypes
import json
import os
import shutil
import subprocess

from subtitle_paths import CUDA_DIR, FF, PROBE


def _version(name, executable):
    try:
        result = subprocess.run(
            [str(executable), '-version'], capture_output=True, timeout=4,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except FileNotFoundError:
        return 'missing'
    except (OSError, subprocess.TimeoutExpired):
        return 'broken'
    expected = (name + ' version ').encode()
    return '' if result.returncode == 0 and result.stdout.strip().startswith(expected) else 'broken'


def _load_cuda_dlls():
    # Match the worker's CUDA directory preference without changing the GUI's PATH.
    folders = [p for p in os.get_exec_path() if os.path.isabs(p)]
    if CUDA_DIR and CUDA_DIR.is_dir():
        folders.insert(0, str(CUDA_DIR))
    for name in ('cublas64_12.dll', 'cudnn64_9.dll'):
        path = next((os.path.join(p, name) for p in folders if os.path.isfile(os.path.join(p, name))), None)
        if not path:
            raise FileNotFoundError(name)
        ctypes.WinDLL(path)


def _cuda():
    try:
        import ctranslate2
        if not ctranslate2.get_cuda_device_count():
            return 'no_gpu'
        if 'int8_float32' not in ctranslate2.get_supported_compute_types('cuda', 0):
            return 'runtime'
        if os.name == 'nt':
            _load_cuda_dlls()
    except Exception:
        # Native extension imports and driver queries can fail independently of FFmpeg.
        return 'runtime'
    return ''


def check(name):
    if name == 'ffmpeg':
        return _version(name, FF)
    if name == 'ffprobe':
        return _version(name, PROBE)
    if name == 'cuda':
        return _cuda()
    if name == 'codex':
        return '' if shutil.which('codex.exe') or shutil.which('codex.cmd') else 'missing'
    raise ValueError(name)


if __name__ == '__main__':
    print(json.dumps({name: check(name) for name in ('ffmpeg', 'ffprobe', 'cuda', 'codex')}))
