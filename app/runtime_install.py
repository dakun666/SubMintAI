"""Stage verified Windows tools in the project, without modifying system packages."""
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
from pathlib import Path

from subtitle_paths import CUDA_DIR, LOCAL_CUDA, LOCAL_FFMPEG


class InstallError(RuntimeError):
    def __init__(self, zh, en):
        super().__init__(en)
        self.zh = zh


def _manual_setup(component):
    if sys.platform == 'darwin':
        if component == 'ffmpeg':
            return 'On macOS, run brew install ffmpeg.'
        return 'macOS uses CPU transcription. CUDA is not supported.'
    if sys.platform.startswith('linux'):
        if component == 'ffmpeg':
            return 'Install FFmpeg with your package manager, e.g. apt install ffmpeg on Debian or Ubuntu.'
        return ("On Linux, use CPU transcription or run python -m pip install nvidia-cublas-cu12 "
                "'nvidia-cudnn-cu12==9.*' and add both package lib directories to LD_LIBRARY_PATH before launch.")
    return 'Automatic installation requires Windows x64.'


def install_runtime(component, *, accept_nvidia_license=False, run_download=None) -> Path | None:
    """Return the installed folder or None on cancellation. The GUI supplies its own progress dialog."""
    if component not in ('ffmpeg', 'cuda'):
        raise ValueError(component)
    if sysconfig.get_platform() != 'win-amd64':
        raise RuntimeError(_manual_setup(component))
    if component == 'cuda':
        if accept_nvidia_license is not True:
            raise RuntimeError('Accept the NVIDIA license terms before downloading CUDA libraries.')
        if CUDA_DIR != LOCAL_CUDA or LOCAL_CUDA.exists():
            raise InstallError(
                '已指定自定义运行库或本地目录已存在。请检查 SUBTITLE_CUDA_DIR、显卡驱动和运行库，程序不会覆盖已有文件。',
                'A custom path or local installation exists. Check SUBTITLE_CUDA_DIR, drivers and libraries. No files were overwritten.')
        destination, space_mb = LOCAL_CUDA, 3000
    else:
        destination, space_mb = LOCAL_FFMPEG, 400

    destination.parent.mkdir(exist_ok=True)
    if shutil.disk_usage(destination.parent).free < space_mb * 1_000_000:
        raise InstallError(f'请预留 {space_mb} MB 空间。', f'Free up at least {space_mb} MB of disk space.')
    script = f'download_{component}.py'
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='install-') as work:
        if run_download is None:
            # Inherit stdout so CLI consumers receive the worker's JSON progress lines.
            failed = subprocess.run([sys.executable, str(Path(__file__).with_name(script)), work]).returncode
        else:
            result = run_download(script, work)
            if result == 0:
                return None
            failed = result != 1
        staged = Path(work) / destination.name
        if failed or not staged.is_dir():
            raise OSError('Download or verification failed.')
        backup = None
        if component == 'ffmpeg' and destination.is_dir():
            backup = destination.with_name(f'ffmpeg-backup-{time.time_ns()}')
            destination.rename(backup)
        try:
            staged.rename(destination)
        except OSError:
            if backup:
                backup.rename(destination)
            raise
    return destination
