"""Resolve local dependencies without scanning other projects."""
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = os.getenv("PYVIDEOTRANS_HOME")
LOCAL_FFMPEG = ROOT / ".submint" / "ffmpeg"
LOCAL_CUDA = ROOT / ".submint" / "cuda-runtime"
CUDA_DIR = Path(os.getenv("SUBTITLE_CUDA_DIR") or LOCAL_CUDA).resolve()
MODEL = Path(os.environ["SUBTITLE_MODEL"]).resolve() if os.getenv("SUBTITLE_MODEL") else None


def tool(name):
    if LOCAL_FFMPEG.is_dir():
        return LOCAL_FFMPEG / (name + ".exe")
    if HOME:
        local = Path(HOME).resolve() / "ffmpeg" / (name + ".exe")
        if local.is_file():
            return local
    return Path(shutil.which(name) or name)


FF = tool("ffmpeg")
PROBE = tool("ffprobe")
