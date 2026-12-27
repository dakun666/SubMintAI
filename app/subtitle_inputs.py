"""Video discovery shared by the desktop queue and CLI."""
from pathlib import Path

FORMATS = ('.mp4', '.mkv', '.mov', '.avi', '.webm', '.m4v', '.ts', '.m2ts')
LANGUAGES = {'en': '英语', 'ja': '日语', 'ko': '韩语', 'fr': '法语', 'de': '德语', 'es': '西班牙语', 'zh': '中文'}
EXPORTS = tuple(f'.{prefix}{lang}.{ext}.mkv' for lang in (*LANGUAGES, 'orig')
                for prefix in ('', 'zh-', 'en-') for ext in ('ass', 'srt'))


def videos(paths):
    for path in map(Path, paths):
        folder = path.is_dir()
        files = sorted(path.rglob('*')) if folder else [path]
        for file in files:
            if folder and file.name.lower().endswith(EXPORTS):
                continue
            if file.suffix.lower() in FORMATS and file.is_file():
                yield file.resolve()
