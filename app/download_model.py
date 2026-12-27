"""Download only a user-selected multilingual Whisper model in a worker process."""
import inspect
import json
import sys
import time
from contextlib import nullcontext
from pathlib import Path

from subtitle_library import validate_model
from subtitle_paths import ROOT

MODELS = ('tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3', 'large-v3-turbo')
MODELS += tuple('ggml-' + name for name in MODELS)
FILES = ('config.json', 'preprocessor_config.json', 'tokenizer.json', 'vocabulary.json', 'vocabulary.txt', 'model.bin')


def download_folder(name):
    if name not in MODELS:
        raise ValueError(name)
    return ROOT / 'models' / 'downloads' / name


def download(name):
    from faster_whisper.utils import _MODELS
    from huggingface_hub import HfApi, file_download, hf_hub_download
    from tqdm.auto import tqdm

    folder = download_folder(name)
    ggml = name.startswith('ggml-')
    repo = 'ggerganov/whisper.cpp' if ggml else _MODELS[name]
    files = (name + '.bin',) if ggml else FILES
    required = set(files) if ggml else {'config.json', 'tokenizer.json', 'model.bin'}
    try:
        info = HfApi().model_info(repo, files_metadata=True, token=False, timeout=15)
    except (OSError, RuntimeError, ValueError):
        # Preserve the offline behavior of snapshot_download for completed models.
        return validate_model(folder)
    sizes = {f.rfilename: f.size for f in info.siblings if f.rfilename in files}
    if not required <= sizes.keys() or any(type(s) is not int or s <= 0 for s in sizes.values()):
        raise ValueError('Missing model file sizes')
    total = sum(sizes.values())
    done = 0
    last = 0

    def report(value, force=False):
        nonlocal last
        now = time.monotonic()
        if force or now - last >= 0.2:
            last = now
            print(json.dumps(dict(done=value, total=total, percent=min(99, value * 100 // total))), flush=True)

    class ByteProgress(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs.pop('name', None)
            super().__init__(*args, **dict(kwargs, disable=True))
            report(done + min(size, int(self.n)), True)

        def update(self, n=1):
            self.n += n
            report(done + min(size, int(self.n)))

    options = {}
    legacy = getattr(file_download, '_get_progress_bar_context', None)
    if 'tqdm_class' in inspect.signature(hf_hub_download).parameters:
        options['tqdm_class'] = ByteProgress
    elif legacy:
        # Hub 0.x only exposes per-file progress here. This worker downloads one file at a time.
        def progress_context(*, initial=0, total=None, _tqdm_bar=None, **kwargs):
            if _tqdm_bar is not None:
                return nullcontext(_tqdm_bar)
            return ByteProgress(initial=initial, total=total)
        file_download._get_progress_bar_context = progress_context
    try:
        report(0, True)
        for filename in files:
            if filename not in sizes:
                continue
            size = sizes[filename]
            path = hf_hub_download(repo, filename, revision=info.sha, local_dir=folder, token=False, **options)
            if Path(path).stat().st_size != size:
                raise ValueError('Incomplete model file')
            done += size
            report(done, True)
    finally:
        if legacy:
            file_download._get_progress_bar_context = legacy
    return validate_model(folder)


if __name__ == '__main__':
    download(sys.argv[1])
