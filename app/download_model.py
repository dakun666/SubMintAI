"""Download only a user-selected multilingual Whisper model in a worker process."""
import sys

from subtitle_library import validate_model
from subtitle_paths import ROOT

MODELS = ('tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3', 'large-v3-turbo')


def download_folder(name):
    if name not in MODELS:
        raise ValueError(name)
    return ROOT / 'models' / 'downloads' / name


def download(name):
    from faster_whisper.utils import download_model

    folder = download_folder(name)
    download_model(name, output_dir=str(folder), use_auth_token=False)
    return validate_model(folder)


if __name__ == '__main__':
    download(sys.argv[1])
