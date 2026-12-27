"""Resolve local dependencies without scanning other projects."""
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = os.getenv("PYVIDEOTRANS_HOME")
CUDA_DIR = Path(os.environ["SUBTITLE_CUDA_DIR"]).resolve() if os.getenv("SUBTITLE_CUDA_DIR") else None
MODEL = Path(os.environ["SUBTITLE_MODEL"]).resolve() if os.getenv("SUBTITLE_MODEL") else None


def tool(name):
    if HOME:
        local = Path(HOME).resolve() / "ffmpeg" / (name + ".exe")
        if local.is_file():
            return local
    return Path(shutil.which(name) or name)


FF = tool("ffmpeg")
PROBE = tool("ffprobe")
