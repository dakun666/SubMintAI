"""Download pinned archives and extract only the requested files."""
import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile


def extract_verified(folder, url, expected, size, members, done=0, total=None):
    digest = hashlib.sha256()
    last_percent = -1
    with tempfile.TemporaryFile(dir=folder.parent) as package:
        with urllib.request.urlopen(url, timeout=60) as response:
            while block := response.read(1024 * 1024):
                if package.tell() + len(block) > size:
                    raise ValueError('Unexpected download size')
                package.write(block)
                digest.update(block)
                percent = int(99 * (done + package.tell()) / (total or size))
                if percent != last_percent:
                    print(json.dumps({'percent': percent}), flush=True)
                    last_percent = percent
        if package.tell() != size or digest.hexdigest() != expected:
            raise ValueError('Package verification failed')
        with zipfile.ZipFile(package) as archive:
            for member in members:
                name = member.rsplit('/', 1)[-1]
                with archive.open(member) as src, (folder / name).open('xb') as dst:
                    shutil.copyfileobj(src, dst)
