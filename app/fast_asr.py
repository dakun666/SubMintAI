"""Offline multilingual speech recognition for the subtitle queue."""
import hashlib
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from itertools import chain, product
from pathlib import Path

from dependency_check import check
from ffmpeg_progress import run_progress
from runtime_io import atomic_json
from subtitle_library import ggml_model
from subtitle_paths import FF, PROBE, MODEL, CUDA_DIR

RATE = 16000
MODEL_FILES = ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt",
               "vocabulary.json", "preprocessor_config.json")
CJK = r"\u3040-\u30ff\u3400-\u9fff"


def _clean(text):
    text = re.sub(r"\*{3,}", "[bleep]", text)
    return re.sub(fr"(?<=[{CJK}，。！？、；：]) +(?=[{CJK}，。！？、；：])", "", text)


def _units(text):
    return re.findall(fr"[{CJK}]|[^{CJK}\s]+", text.lower())


def _cut(audio):
    """Find a speech pause near eight minutes, never discard samples."""
    import numpy as np
    from faster_whisper.vad import get_speech_timestamps, VadOptions

    start = 420 * RATE
    tail = audio[start:480 * RATE]
    speech = get_speech_timestamps(tail, VadOptions(min_silence_duration_ms=320, speech_pad_ms=40))
    gaps = [(a['end'], b['start']) for a, b in zip(speech, speech[1:])]
    if gaps:
        left, right = max(gaps, key=lambda g: g[1]-g[0])
        if right - left >= RATE // 5:
            return start + (left + right) // 2
    # Continuous track noise sometimes prevents VAD finding any pause.
    window = RATE // 5
    quiet = np.argmin(np.mean(tail.reshape(-1, window)**2, axis=1))
    return start + int(quiet)*window + window//2


def _audio(video, job, audio_progress):
    import numpy as np

    pcm = job / 'audio.pcm'
    tmp = job / 'extracting.pcm'
    cached = pcm.exists()
    if cached:
        if pcm.stat().st_size % 2:
            raise ValueError("缓存音频不完整")
        total = pcm.stat().st_size / (2 * RATE)
        if audio_progress:
            audio_progress(total, total, True)
    else:
        total = float(subprocess.check_output([
            str(PROBE), "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video),
        ], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    if not 0 < total < float("inf"):
        raise ValueError("视频时长无效")

    def report(stage, done, total, **_):
        if audio_progress:
            audio_progress(done, total, False)

    with ThreadPoolExecutor(max_workers=1) as worker:
        extracting = None
        if not cached:
            tmp.write_bytes(b'')  # A stopped extraction may have left an incomplete tail.
            extracting = worker.submit(run_progress, [
                FF, "-nostdin", "-v", "error", "-xerror", "-y", "-i", video,
                "-map", "0:a:0", "-ac", "1", "-ar", RATE, "-f", "s16le", tmp,
            ], total, report, "audio", "提取音频")
        offset = 0
        window = RATE * 510
        while True:
            if extracting and extracting.done():
                extracting.result()
                if not tmp.stat().st_size or tmp.stat().st_size % 2:
                    raise ValueError('提取的音频为空或不完整')
                tmp.replace(pcm)
                extracting = None
                total = pcm.stat().st_size / (2 * RATE)
            if extracting and (not tmp.exists() or tmp.stat().st_size < (offset + window)*2):
                try:
                    extracting.result(timeout=.3)
                except TimeoutError:
                    pass
                continue
            path = tmp if extracting else pcm
            count = min(window, path.stat().st_size // 2 - offset)
            if count <= 0:
                break
            samples = np.fromfile(str(path), dtype='<i2', count=count, offset=offset*2)
            if len(samples) != count:
                raise ValueError('读取音频不完整')
            audio = samples.astype('float32') / 32768
            if count == window:
                audio = audio[:_cut(audio)]
            yield offset, audio, total
            offset += len(audio)


def _tokens(segments):
    for seg in segments:
        words = seg.words or []
        # Collapse decoder loops without removing genuine radio repetitions.
        text = re.sub(r"(?i)\b(la|na|oh|ah)(?:[, ]+\1\b){7,}[, ]*", "… ", seg.text)
        if text != seg.text:
            text = text.strip(" …,")
            if text and words:
                words = [w for w in words if w.word.strip(" .,").lower() not in {"la","na","ah","oh"}]
                if words:
                    yield words[0].start, words[-1].end, " " + text
            continue
        if "".join(w.word for w in words).strip() != seg.text.strip():
            yield seg.start, seg.end, " " + seg.text.strip()
        else:
            for i, word in enumerate(words):
                yield word.start, word.end, word.word if i else " " + word.word.lstrip()


def _cues(tokens, duration):
    text = ""
    start = end = 0.0
    for left, right, token in tokens:
        if not token.strip():
            continue
        left, right = round(float(left), 3), round(float(right), 3)
        span = end - start
        # Keep driver names and numbered corners together at a soft line limit.
        last = text.rsplit(" ", 1)[-1]
        first = token.lstrip()[0]
        pair = ((last[:1].isupper() and first.isupper()) or
                (last.lower() in ("turn", "lap") and first.isdigit()))
        if text and max(end, left) < duration - .1 and (
                left - end >= .65 or right - start > 7.25 or
                (not pair and (right - start > 6.5 or len(text) + len(token) > 105)) or
                (span >= 1.6 and text.endswith((".", "!", "?", "。", "！", "？"))) or
                (span >= 3.0 and text.endswith((",", ";", ":", "，", "；", "：")))):
            yield dict(start=start, end=end, text=_clean(text))
            text = ""
        if not text:
            start = max(end, left)
            token = token.lstrip()
        text += token
        end = min(duration, max(end, right, round(start + .1, 3)))
    if text:
        yield dict(start=start, end=end, text=_clean(text))


def _short_gap(audio, model, start, end, language="en", hotwords=None):
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    a, b = round(start*RATE), round(end*RATE)
    if not get_speech_timestamps(audio[a:b], VadOptions(threshold=.2)):
        return
    # Hints can drown out short radio messages. Retry unprompted only after VAD found speech.
    windows = (6*RATE, 5*RATE//2)
    for hints, pad in product((hotwords, None) if hotwords else (None,), windows):
        base = max(0, a - pad)
        segments, _ = model.transcribe(audio[base:b+pad], language=language, beam_size=5, hotwords=hints,
                                      temperature=0.0, word_timestamps=True, condition_on_previous_text=False)
        words = [w for s in segments if s.avg_logprob > -.65 and s.compression_ratio < 2.4
                 and (not hints or s.no_speech_prob < .6)
                 for w in s.words or [] if start < base/RATE + (w.start+w.end)/2 < end]
        text = _clean(''.join(w.word for w in words).strip())
        if len(set(_units(text))) >= 3:
            yield dict(start=start, end=end, text=text)
            return


def _recover_gaps(cues, audio, model, language="en", hotwords=None):
    # Recheck isolated gaps with a more sensitive VAD, without decoding the whole race twice.
    end = 0
    duration = len(audio) / RATE
    for cue in chain(cues, [None]):
        right = cue["start"] if cue else duration
        if end and cue and 3.5 <= right - end < 6:
            yield from _short_gap(audio, model, end, right, language, hotwords)
        elif right - end >= 6:
            missing = audio[round(end * RATE):round(right * RATE)]
            segments, _ = model.transcribe(
                missing, language=language, beam_size=5, temperature=0.0, word_timestamps=True,
                condition_on_previous_text=False, vad_filter=True, hotwords=hotwords,
                vad_parameters=dict(threshold=.28, min_silence_duration_ms=500))
            valid = (s for s in segments if s.no_speech_prob < .6 and s.avg_logprob > -1
                     and s.compression_ratio < 2.4 and s.words and s.end > s.start)
            for extra in _cues(_tokens(valid), right - end):
                if extra["end"] - extra["start"] >= .25 and len(_units(extra["text"])) >= 2:
                    yield dict(start=round(end + extra["start"], 3),
                               end=round(end + extra["end"], 3), text=extra["text"])
        if cue:
            yield cue
            end = cue["end"]


def _readable(cues, duration):
    previous = None
    for cue in cues:
        if previous:
            if previous["text"].lower() in {"the", "a", "an"} and cue["start"] - previous["end"] <= 5:
                cue["text"] = previous["text"] + " " + cue["text"]
                previous = cue
                continue
            span = previous["end"] - previous["start"]
            if (min(span, cue["end"] - cue["start"]) < 1.2
                    and cue["start"] - previous["end"] <= .65
                    and cue["end"] - previous["start"] <= 7.5
                    and len(previous["text"]) + len(cue["text"]) <= 123):
                previous["text"] = _clean(previous["text"] + " " + cue["text"])
                previous["end"] = cue["end"]
                continue
            previous["end"] = min(cue["start"], max(previous["end"], previous["start"] + 1.2))
            yield previous
        previous = cue
    if previous:
        previous["end"] = min(duration, max(previous["end"], previous["start"] + 1.2))
        yield previous


def _read_part(path, key=None):
    try:
        stored = json.loads(path.read_text("utf8"))
        if key is not None and stored["key"] != key:
            return None, None
        if hashlib.sha256(stored["data"].encode()).hexdigest() == stored["sha256"]:
            language, rows = json.loads(stored["data"])
            if isinstance(language, str) and language and isinstance(rows, list):
                return language, rows
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None, None


def cached_language(job):
    language, _ = _read_part(job / "part-0.json")
    return language


def transcribe(video: Path, job: Path, progress, audio_progress=None, source_language="auto",
               model_dir=None, hotwords=None):
    model_dir = model_dir or MODEL
    if model_dir is None:
        raise ValueError("请先下载或导入识别模型，或指定原文字幕")
    ggml = ggml_model(model_dir)
    if not ggml:
        if os.name == "nt" and CUDA_DIR and CUDA_DIR.is_dir() and str(CUDA_DIR) not in os.get_exec_path():
            os.environ["PATH"] = str(CUDA_DIR) + os.pathsep + os.environ.get("PATH", "")
        import ctranslate2
        from faster_whisper import WhisperModel, __version__

    job.mkdir(parents=True, exist_ok=True)
    hotwords = (hotwords or "").strip() or None
    version = [3, 'whisper.cpp-1' if ggml else __version__, str(model_dir.resolve()), source_language, hotwords]
    files = (ggml.name,) if ggml else MODEL_FILES
    for name in files:
        path = model_dir / name
        if name == "model.bin" or path.is_file():
            stat = path.stat()
            version.append([name, stat.st_size, stat.st_mtime_ns])
    language = None if source_language == "auto" else source_language
    model = None
    gpu = not ggml and os.getenv('SUBMINT_CPU_ONLY') != '1' and not check('cuda')
    last = 0
    for offset, audio, total in _audio(video, job, audio_progress):
        progress(offset / RATE, total)
        path = job / f'part-{offset}.json'
        key = version + [language, hashlib.sha256(audio).hexdigest()]
        detected, rows = _read_part(path, key)
        if language and detected != language:
            rows = None
        if rows is not None:
            language = detected
        else:
            if ggml:
                from whisper_cpp import decode
                language, rows, backend = decode(ggml, audio, language, hotwords)
                progress(offset / RATE, total, 'whisper.cpp · ' + backend)
            # CUDA libraries can fail on the first decode, after model construction succeeds.
            while not ggml:
                try:
                    if model is None:
                        compute = "int8_float32" if gpu else "int8"
                        if not gpu and compute not in ctranslate2.get_supported_compute_types("cpu"):
                            compute = "float32"
                        # Keep the runtime default on small CPUs and respect explicit OpenMP tuning.
                        threads = 6 if not gpu and (os.cpu_count() or 0) >= 12 and not os.getenv('OMP_NUM_THREADS') else 0
                        model = WhisperModel(str(model_dir), device="cuda" if gpu else "cpu", cpu_threads=threads,
                                             compute_type=compute, local_files_only=True)
                    segments, info = model.transcribe(audio, language=language, beam_size=5, temperature=0.0,
                                                      word_timestamps=True, vad_filter=True, hotwords=hotwords,
                                                      condition_on_previous_text=False)
                    if hotwords:
                        segments = (s for s in segments if s.no_speech_prob < .6)
                    detected = language or info.language
                    duration = len(audio) / RATE
                    cues = _recover_gaps(_cues(_tokens(segments), duration), audio, model, detected, hotwords)
                    rows = []
                    for cue in _readable(cues, duration):
                        rows.append(cue)
                        progress(offset / RATE + cue["end"], total)
                    language = detected
                    progress(offset / RATE + (rows[-1]['end'] if rows else 0), total, 'CUDA' if gpu else 'CPU')
                    break
                except (RuntimeError, OSError) as error:
                    if not gpu or not re.search("cuda|cublas|cudnn|nvidia|gpu", str(error), re.I):
                        raise
                    gpu = False
                    model = None
            data = json.dumps([language, rows], separators=(',', ':'))
            atomic_json(path, dict(key=key, data=data, sha256=hashlib.sha256(data.encode()).hexdigest()))
        for cue in rows:
            start = round(offset / RATE + cue["start"], 3)
            end = round(offset / RATE + cue["end"], 3)
            if start < last or end <= start:
                raise ValueError("识别时间戳无效")
            last = end
            yield dict(start=start, end=end, text=cue["text"], language=language)
        progress((offset + len(audio)) / RATE, total)
    if not last:
        raise ValueError("没有识别到语音")
    progress(total, total)
