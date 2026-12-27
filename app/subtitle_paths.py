"""Resolve local dependencies without scanning other projects."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FONT = {'win32': 'Microsoft YaHei', 'darwin': 'PingFang SC'}.get(sys.platform, 'Noto Sans CJK SC')
HOME = os.getenv("PYVIDEOTRANS_HOME")
LOCAL_FFMPEG = ROOT / ".submint" / "ffmpeg"
LOCAL_CUDA = ROOT / ".submint" / "cuda-runtime"
CUDA_DIR = Path(os.getenv("SUBTITLE_CUDA_DIR") or LOCAL_CUDA).resolve()
MODEL = Path(os.environ["SUBTITLE_MODEL"]).resolve() if os.getenv("SUBTITLE_MODEL") else None


def tool(name):
    filename = name + ".exe" if sys.platform == 'win32' else name
    local = LOCAL_FFMPEG / filename
    if local.is_file() or (sys.platform == 'win32' and LOCAL_FFMPEG.is_dir()):
        return local
    if HOME:
        local = Path(HOME).resolve() / "ffmpeg" / filename
        if local.is_file():
            return local
    return Path(shutil.which(name) or name)


FF = tool("ffmpeg")
PROBE = tool("ffprobe")
