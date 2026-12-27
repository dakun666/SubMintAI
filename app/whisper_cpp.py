"""Offline whisper.cpp decoding for one mono 16 kHz audio chunk."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave

from subtitle_paths import ROOT


def executable() -> Path | None:
    name = 'whisper-cli.exe' if os.name == 'nt' else 'whisper-cli'
    local = ROOT / '.submint' / 'whisper.cpp' / name
    if local.is_file() and os.access(local, os.X_OK):
        return local
    found = shutil.which(name)
    return Path(found).absolute() if found else None


def probe(exe=None) -> str:
    """Check the CLI interface only. Device selection happens when loading a model."""
    exe = exe or executable()
    if not exe:
        return 'missing'
    try:
        result = subprocess.run([str(exe), '--help'], stdin=subprocess.DEVNULL, capture_output=True,
                                encoding='utf8', errors='replace', timeout=5,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired):
        return 'broken'
    help_text = result.stdout + result.stderr
    if result.returncode or not all(flag in help_text for flag in ('--output-json', '--output-file', '--no-gpu')):
        return 'broken'
    return ''


def _backend(log):
    # Device enumeration and "use gpu = 1" only describe intent, not initialization.
    name = 'unknown'
    for line in log.splitlines():
        if line.startswith('whisper_backend_init_gpu:'):
            if 'no GPU found' in line or 'failed to initialize' in line:
                name = 'CPU'
            elif match := re.fullmatch(r'whisper_backend_init_gpu: using ([A-Za-z0-9_.-]+) backend', line):
                name = match[1]
    return name


def _read(path, duration):
    try:
        data = json.loads(path.read_text('utf8'))
        language = data['result']['language']
        segments = data['transcription']
        if not re.fullmatch('[a-z]{2,3}', language) or not isinstance(segments, list):
            raise ValueError
        rows = []
        for segment in segments:
            offsets = segment['offsets']
            start, end = offsets['from'], offsets['to']
            text = segment['text']
            if type(start) is not int or type(end) is not int or not isinstance(text, str):
                raise ValueError
            start, end = start / 1000, min(end / 1000, duration)
            if start < 0 or end <= start or (rows and start < rows[-1]['start']):
                raise ValueError
            if text.strip():
                rows.append(dict(start=start, end=end, text=text.strip()))
        return language, rows
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError('Invalid whisper-cli JSON output') from exc


def decode(model_path: Path, audio, language: str | None, hotwords: str | None):
    import numpy as np

    exe = executable()
    if not exe:
        raise RuntimeError('whisper-cli not found')
    if audio.ndim != 1 or not audio.size or not np.isfinite(audio).all():
        raise ValueError('Invalid whisper.cpp audio')
    with tempfile.TemporaryDirectory(prefix='submint-asr-') as work:
        with wave.open(str(Path(work) / 'input.wav'), 'wb') as stream:
            stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            stream.writeframes(np.clip(np.rint(audio * 32768), -32768, 32767).astype('<i2').tobytes())
        args = [str(exe), '-m', str(model_path.resolve()), '-f', 'input.wav', '-l', language or 'auto', '-oj']
        if hotwords:
            args.extend(['--prompt', hotwords])
        cpu = os.getenv('SUBMINT_CPU_ONLY') == '1'
        while True:
            prefix = 'cpu' if cpu else 'result'
            cmd = [*args, '-of', prefix]
            if cpu:
                cmd.append('-ng')
            try:
                result = subprocess.run(cmd, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE, encoding='utf8', errors='replace', timeout=3600,
                                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError('whisper-cli timed out') from exc
            except OSError as exc:
                raise RuntimeError('Cannot start whisper-cli') from exc
            if not result.returncode:
                detected, rows = _read(Path(work) / (prefix + '.json'), len(audio) / 16000)
                return detected, rows, 'CPU' if cpu else _backend(result.stderr)
            if cpu or not re.search(r'Vulkan|Metal|CUDA|failed to initialize .* backend', result.stderr, re.I):
                raise RuntimeError(f'whisper-cli failed (exit {result.returncode})')
            cpu = True
