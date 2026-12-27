"""Local text subtitle tracks shared by the desktop preview and the worker."""
import hashlib
import json
import math
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ffmpeg_progress import run_progress
from runtime_io import atomic_json
from subtitle_inputs import language_code
from subtitle_paths import FF, PROBE

# A dropped video must not be interpreted as a playlist or fetch external URLs.
LOCAL_INPUT = ('-protocol_whitelist', 'file', '-format_whitelist',
               'matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,avi,mpegts,mpegtsraw')
PROBE_ERROR = '无法读取内挂字幕信息'
UNSUPPORTED = '指定的内挂字幕轨不是可用的文本字幕，请重新选择'
INVALID = '内挂字幕为空或时间无效，请切换字幕轨或使用语音识别'


@dataclass(frozen=True)
class Track:
    index: int
    language: str
    codec: str
    title: str = ''
    forced: bool = False
    sdh: bool = False
    default: bool = False
    audio_language: str = 'auto'
    duration: float = 0.0

    @property
    def supported(self):
        return self.codec in ('subrip', 'srt', 'ass', 'ssa', 'mov_text', 'webvtt', 'text')


def probe_args(video):
    return ['-v', 'error', *LOCAL_INPUT, '-show_entries',
            'stream=index,codec_type,codec_name:stream_tags=language,title:'
            'stream_disposition=default,forced,hearing_impaired:format=duration',
            '-of', 'json', str(Path(video).absolute())]


def _language(stream):
    tag = stream.get('tags', {}).get('language', '')
    try:
        return language_code(re.split('[-_]', tag.strip().lower(), maxsplit=1)[0])
    except ValueError:
        return 'auto'


def parse_tracks(raw):
    try:
        result = json.loads(raw)
        streams = result['streams']
        if not isinstance(streams, list):
            raise ValueError()
        audio = next((_language(s) for s in streams if s['codec_type'] == 'audio'), 'auto')
        duration = result.get('format', {}).get('duration', 0)
        duration = float(duration) if duration not in ('N/A', None) else 0
        if not math.isfinite(duration) or duration < 0:
            duration = 0
        tracks = []
        for stream in streams:
            if stream['codec_type'] != 'subtitle':
                continue
            index = stream['index']
            codec = stream.get('codec_name', 'unknown')
            if type(index) is not int or index < 0 or not re.fullmatch('[a-z0-9_]{1,48}', codec):
                raise ValueError()
            title = stream.get('tags', {}).get('title', '')
            title = ''.join(c if c.isprintable() else ' ' for c in title[:100]).strip()
            flags = stream.get('disposition', {})
            words = title.replace('_', ' ')
            forced = flags.get('forced') == 1 or bool(re.search(r'\bforced\b|强制|強制', words, re.I))
            sdh = flags.get('hearing_impaired') == 1 or bool(re.search(
                r'\b(sdh|cc|hearing[ -]impaired|closed captions?)\b|听障|聽障', words, re.I))
            tracks.append(Track(index, _language(stream), codec, title, forced, sdh,
                                flags.get('default') == 1, audio, duration))
        return tracks
    except (KeyError, ValueError, AttributeError, TypeError, OverflowError, RecursionError) as exc:
        raise RuntimeError(PROBE_ERROR) from exc


def probe(video):
    try:
        raw = subprocess.check_output([PROBE, *probe_args(video)], stdin=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, timeout=15,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(PROBE_ERROR) from exc
    return parse_tracks(raw)


def choose(tracks, source_language, index=None):
    if index is not None:
        track = next((t for t in tracks if t.index == index), None)
        if type(index) is not int or track is None:
            raise ValueError('指定的内挂字幕轨不存在，请重新选择')
        if not track.supported:
            raise ValueError(UNSUPPORTED)
        return track
    eligible = (t for t in tracks if t.supported and not t.forced
                and source_language in ('auto', t.language))
    return min(eligible, default=None, key=lambda t: (
        t.audio_language != 'auto' and t.language != t.audio_language,
        t.sdh, not t.default, t.index))


def extract(video, track, job, progress):
    """Run under the worker's per-video, per-track job lock."""
    import pysubs2

    if not track.supported:
        raise ValueError(UNSUPPORTED)
    source = job / 'embedded.srt'
    stamp = job / 'embedded.json'
    try:
        saved = json.loads(stamp.read_text('utf8'))
        if saved == [track.index, hashlib.sha256(source.read_bytes()).hexdigest()]:
            return source
    except (OSError, ValueError):
        pass

    def report(_, done, total, **kwargs):
        progress(done, total)

    with tempfile.TemporaryDirectory(dir=job) as folder:
        tmp = Path(folder) / 'track.srt'
        codec = 'copy' if track.codec in ('subrip', 'srt') else 'srt'
        cmd = [FF, '-nostdin', '-v', 'error', '-xerror', '-n', *LOCAL_INPUT,
               '-i', video, '-map', f'0:{track.index}', '-c:s', codec, tmp]
        try:
            run_progress(cmd, track.duration, report, 'subtitle', '提取内挂字幕')
        except (OSError, RuntimeError) as exc:
            raise RuntimeError('内挂字幕提取失败，请切换字幕轨或使用语音识别') from exc
        data = tmp.read_bytes()
        try:
            rows = pysubs2.SSAFile.from_string(data.decode('utf-8-sig'), format_='srt')
        except ValueError as exc:
            raise ValueError(INVALID) from exc
        if (not rows or any(r.start < 0 or r.duration <= 0 or not r.plaintext.strip() for r in rows)
                or any(a.start > b.start for a, b in zip(rows, rows[1:]))):
            raise ValueError(INVALID)
        tmp.replace(source)
        atomic_json(stamp, [track.index, hashlib.sha256(data).hexdigest()])
    return source
