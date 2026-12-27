"""Build a pinned whisper-cli with embedded Metal shaders or Vulkan support."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from subtitle_paths import ROOT
from whisper_cpp import probe


VERSION = '1.9.6'
URL = f'https://codeload.github.com/ggml-org/whisper.cpp/zip/refs/tags/v{VERSION}'
SHA256 = 'b30a7eb598a85356d85ef31e1116b2dd22edeeb45393262cc2ee40ba64745011'
SIZE = 11_215_956


def _progress(percent):
    print(json.dumps({'percent': percent}), flush=True)


def _source(work):
    digest = hashlib.sha256()
    with tempfile.TemporaryFile(dir=work) as archive:
        with urllib.request.urlopen(URL, timeout=60) as response:
            while block := response.read(512 * 1024):
                if archive.tell() + len(block) > SIZE:
                    raise ValueError('Unexpected whisper.cpp download size')
                archive.write(block)
                digest.update(block)
                _progress(40 * archive.tell() // SIZE)
        if archive.tell() != SIZE or digest.hexdigest() != SHA256:
            raise ValueError('whisper.cpp source verification failed')
        with zipfile.ZipFile(archive) as package:
            package.extractall(work)
    return work / f'whisper.cpp-{VERSION}'


def _backend():
    machine = platform.machine().lower()
    if sys.maxsize > 2**32:
        if sys.platform == 'darwin' and machine == 'arm64':
            return 'METAL'
        if sys.platform in ('win32', 'linux') and machine in ('amd64', 'x86_64'):
            return 'VULKAN'
    raise RuntimeError('Requires Windows x64, Linux x86_64 or macOS arm64.')


def install() -> Path:
    backend = _backend()
    destination = ROOT / '.submint' / 'whisper.cpp'
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Local whisper.cpp folder already exists. No files were overwritten.')
    cmake = shutil.which('cmake')
    if not cmake:
        raise RuntimeError('Install CMake 3.24+ and a C/C++ compiler first.')
    if backend == 'VULKAN':
        sdk = os.getenv('VULKAN_SDK')
        if not shutil.which('glslc') and not (sdk and shutil.which('glslc', path=str(Path(sdk) / 'Bin'))):
            raise RuntimeError('Install the Vulkan SDK with glslc and SPIRV-Headers first.')
    destination.parent.mkdir(exist_ok=True)
    if shutil.disk_usage(destination.parent).free < 2_000_000_000:
        raise OSError('Free up at least 2 GB for the whisper.cpp build.')

    name = 'whisper-cli.exe' if sys.platform == 'win32' else 'whisper-cli'
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='wcpp-') as folder:
        work = Path(folder)
        source = _source(work)
        build = work / 'build'
        configure = [cmake, '-S', source, '-B', build, '-DCMAKE_BUILD_TYPE=Release',
                     '-DBUILD_SHARED_LIBS=OFF', '-DWHISPER_BUILD_TESTS=OFF', '-DWHISPER_BUILD_SERVER=OFF',
                     f'-DGGML_{backend}=ON']
        if backend == 'METAL':
            configure.append('-DGGML_METAL_EMBED_LIBRARY=ON')
        _progress(45)
        subprocess.run(configure, cwd=work, stdout=sys.stderr, check=True)
        _progress(55)
        subprocess.run([cmake, '--build', build, '--config', 'Release', '--target', 'whisper-cli',
                        '--parallel', '2'], cwd=work, stdout=sys.stderr, check=True)
        _progress(95)
        binary = build / 'bin' / 'Release' / name
        if not binary.is_file():
            binary = build / 'bin' / name
        staged = work / 'stage'
        staged.mkdir()
        shutil.copy2(binary, staged / name)
        shutil.copy2(source / 'LICENSE', staged / 'LICENSE')
        if probe(staged / name):
            raise RuntimeError('Built whisper-cli failed verification. Check the GPU runtime and drivers.')
        staged.rename(destination)
    _progress(99)
    return destination / name


if __name__ == '__main__':
    try:
        install()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        raise SystemExit(str(exc)) from None
