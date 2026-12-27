"""Run one subtitle job, overlapping extraction, transcription and translation."""
import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from pathlib import Path

from dependency_check import check
from fast_asr import MODEL_FILES, cached_language, transcribe
from runtime_io import acquire_lock, release_lock, atomic_json
from subtitle_inputs import LANGUAGES, language_code, match_source
from subtitle_job import add_options, output_fields
from subtitle_library import ggml_model, load_library, validate_model
from subtitle_paths import ROOT, MODEL
from subtitle_timing import Timeline, clock_text
from subtitle_translation import base_prompt, matches_target, proofread, translate, translation_step

CACHE = ROOT / 'projects/fast-subtitles'
BATCH = 96
MAX_TRANSLATIONS = 4


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    st = path.stat()
    return str(path), st.st_size, st.st_mtime_ns


def emit(stage, percent, message, **extra):
    print(json.dumps(dict(stage=stage, percent=int(percent), message=message, **extra),
                     ensure_ascii=False), flush=True)


def read_source(path):
    import pysubs2

    subs = pysubs2.load(str(path), encoding='utf-8-sig')
    for s in subs:
        if not s.is_comment and (text := s.plaintext.strip()):
            yield dict(start=s.start/1000, end=s.end/1000, text=text)


def pipeline(video, sidecar, job, reviews, clock, library, source_language, model_dir, ai):
    source = job / 'source.srt'
    cached = not sidecar and source.exists()
    rows, pending = [], {}
    ratio = done = submitted = reused = 0
    pool = error = None
    target = next(iter(reviews), None)
    reading = '读取原文' if cached or sidecar else '语音识别'

    def audio(done_s, total_s, hit):
        if hit or done_s >= total_s:
            clock.finish('提取音频', clock_text(total_s), hit)
        else:
            clock.update('提取音频', int(100 * done_s / total_s), f'{clock_text(done_s)} / {clock_text(total_s)}')

    def translation():
        if submitted:
            total = len(rows)
            progress = int(100 * ratio * done / total)
            detail = f'已译 {done} / {total} 条'
            if ratio < 1:
                detail += ' · 总数随识别更新，进度为估算'
            if reused:
                detail += f' · 复用 {reused} 条'
            clock.update(translation_step(target), progress, detail)

    backend = ''

    def progress(seconds, total, device=None):
        nonlocal ratio, backend
        if device:
            backend = ' · ' + device
        ratio = min(.9999, seconds / total)
        clock.update(reading, int(100 * ratio), f'{clock_text(seconds)} / {clock_text(total)} · {len(rows)} 条{backend}')
        collect()

    def collect(block=False):
        nonlocal done, reused, error
        if block:
            wait(pending, return_when=FIRST_COMPLETED)
        for future in list(pending):
            if not future.done():
                continue
            offset = pending.pop(future)
            if failure := future.exception():
                # Stop sending batches, but finish and cache the transcript for retry.
                error = error or failure
                continue
            values, hit = future.result()
            for n, text in enumerate(values, offset):
                rows[n][target] = text
            done += len(values)
            if hit:
                reused += len(values)
        translation()

    def submit():
        nonlocal submitted, pool
        if pool is None:
            pool = stack.enter_context(ThreadPoolExecutor(max_workers=MAX_TRANSLATIONS))
        end = min(submitted + BATCH, len(rows))
        def lines(a, b):
            return [r['source'] for r in rows[a:b]]
        future = pool.submit(translate, job, submitted + 1, lines(submitted, end),
                             lines(max(0, submitted-3), submitted), lines(end, end+3), library, target, ai)
        pending[future] = submitted
        submitted = end
        translation()

    if cached or sidecar:
        clock.update(reading, detail='读取已识别字幕' if cached else sidecar.name)
        stream = read_source(source if cached else sidecar)
    else:
        clock.update('提取音频', detail='正在读取音轨')
        stream = transcribe(video, job, progress, audio_progress=audio, source_language=source_language,
                            model_dir=model_dir, hotwords=' '.join(library['hotwords']) or None)
    with ExitStack() as stack:
        for cue in stream:
            text = ' '.join(cue['text'].split())
            if not text or cue['start'] < 0 or cue['end'] <= cue['start'] or (rows and cue['start'] < rows[-1]['start']):
                raise ValueError(f'原文字幕第 {len(rows)+1} 条时间或内容错误')
            if not rows and source_language == 'auto' and cue.get('language') in LANGUAGES:
                source_language = cue['language']
                if source_language in reviews:
                    review = reviews.pop(source_language)
                    with clock.lock:
                        del clock.steps[translation_step(source_language)], clock.steps[review]
                    target = next(iter(reviews), None)
            rows.append(dict(start=cue['start'], end=cue['end'], source=text))
            if (target and not error and len(pending) < MAX_TRANSLATIONS
                    and len(rows) >= submitted + BATCH + 3):
                submit()
        if not rows:
            raise ValueError('没有可用的原文字幕')
        if not cached and not sidecar:
            import pysubs2
            from subtitle_export import save_srt

            tmp = job / 'source.tmp.srt'
            save_srt(rows, tmp, ('source',))
            if len(pysubs2.load(str(tmp), encoding='utf8')) != len(rows):
                raise ValueError('原文字幕保存后条数不符，保留音频以便恢复')
            tmp.replace(source)
            try:
                (job / 'audio.pcm').unlink(missing_ok=True)
            except OSError:
                emit('已保留临时音频', 50, '临时音频正在使用，不影响导出')
        ratio = 1
        clock.finish(reading, f'{len(rows)} 条{backend}', cached)
        # The first language can start during ASR. Reuse its pool and source rows for the next.
        for target, review in reviews.items():
            while not error and submitted < len(rows):
                if len(pending) == MAX_TRANSLATIONS:
                    collect(block=True)
                else:
                    submit()
            while pending:
                collect(block=True)
            if error:
                raise error
            matches = sum(row['source'] in library['phrases'] for row in rows) if matches_target(library, target) else 0
            clock.finish(translation_step(target), f'{done} 条 · 整句命中 {matches} 条 · 缓存或整批复用 {reused} 条', reused == done)
            proofread(rows, job, library, clock, target, ai, step=review)
            done = submitted = reused = 0
    return rows, source_language


def resolve_source(video, args):
    sidecar = None
    if args.english:
        sidecar = Path(args.english).resolve(strict=True)
    elif args.subtitle_track is None and not args.transcribe:
        sidecar = match_source(video, args.source_language)
    if root := os.environ.get('SUBMINT_MEDIA_ROOT'):
        # Check the worker's actual selection, including automatically matched sidecars.
        for path in (video, sidecar, Path(args.output)):
            if path and not path.resolve().is_relative_to(root):
                raise ValueError('Media path outside the allowed directory.')
    if sidecar or args.transcribe:
        return sidecar, None

    from embedded_subtitles import choose, probe

    try:
        tracks = probe(video)
    except RuntimeError:
        if args.subtitle_track is not None:
            raise
        # An unavailable probe must not block a cached transcript.
        return None, None
    return None, choose(tracks, args.source_language, args.subtitle_track)


def extract_track(video, track, job, clock):
    from embedded_subtitles import extract

    detail = f'#{track.index} · {track.codec}'
    reused = True

    def progress(done, total):
        nonlocal reused
        reused = False
        percent = min(99, int(100 * done / total)) if total else None
        elapsed = clock_text(done) + (' / ' + clock_text(total) if total else '')
        clock.update('提取内挂字幕', percent, f'{detail} · {elapsed}')

    clock.update('提取内挂字幕', detail=detail)
    path = extract(video, track, job, progress)
    clock.finish('提取内挂字幕', detail, reused)
    return path


def run(args):
    video = Path(args.video).resolve(strict=True)
    sidecar, track = resolve_source(video, args)
    library = load_library(args.library) if args.library else dict(name='通用', terms={}, phrases={}, hotwords=[])
    model_dir = args.model_dir or MODEL
    if sidecar:
        source = identity(sidecar)
    elif track:
        source = ('embedded-v1', track.index, track.codec, track.language)
    else:
        if not model_dir:
            raise ValueError('请先下载或导入识别模型，或指定原文字幕')
        model_dir = validate_model(model_dir)
        ggml = ggml_model(model_dir)
        source = ('asr-v5', args.source_language, library['hotwords'], str(model_dir),
                  ['whisper.cpp-1', identity(ggml)] if ggml else
                  [identity(model_dir / name) for name in MODEL_FILES if (model_dir / name).is_file()])
    key = digest(repr((identity(video), source)).encode())[:20]
    job = CACHE / key
    job.mkdir(parents=True, exist_ok=True)
    args.output = Path(args.output).resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    fields = tuple(args.languages.split(',')) if args.languages else output_fields(args.language or 'en')
    ai = (args.ai_cli, args.ai_model)
    lock = acquire_lock(job / 'run.lock')
    try:
        detected = track.language if track and track.language != 'auto' else args.source_language
        if detected == 'auto':
            if sidecar:
                try:
                    suffix = language_code(Path(sidecar.stem).suffix[1:].lower())
                    if suffix in LANGUAGES:
                        detected = suffix
                except ValueError:
                    pass  # A user-supplied filename may not include a language.
            elif (job / 'source.srt').exists():
                saved = cached_language(job)
                if saved in LANGUAGES:
                    detected = saved
        targets = [field for field in fields if field not in ('source', detected)]
        if targets and args.ai_cli == 'deepseek' and args.ai_model:
            raise ValueError('DeepSeek Harness 仅支持在 DSH 中配置模型')
        if targets and args.format == 'ass' and len(fields) == 2 and args.en_font_size >= args.font_size:
            raise ValueError('双语字幕的第二行字号必须小于主字幕字号')
        signature = [args.output, args.format, args.delivery, args.source_language, fields]
        if args.delivery == 'mkv':
            signature.append('localized-tracks-v2')
        if args.format == 'ass':
            signature += [args.font, args.font_size, args.position, args.margin]
            if len(fields) == 2:
                signature += [args.en_font, args.en_font_size]

        def stamp_path(language):
            key = signature + [language]
            for target in targets:
                if target != language:
                    key.extend([target, ai, base_prompt(target), library.get('context'), library.get('review_prefixes')])
                    if matches_target(library, target):
                        key.extend([library['terms'], library['phrases']])
            return job / (digest(repr(key).encode())[:20]+'.done.json')

        stamp = stamp_path(detected)
        if stamp.exists():
            try:
                state = json.loads(stamp.read_text('utf8'))
            except ValueError:
                state = None
        else:
            state = None
        if isinstance(state, dict) and isinstance(state.get('output'), str):
            old = Path(state['output'])
            if (old.parent == args.output and old.is_file() and list(identity(old)) == state.get('file')
                    and (args.delivery == 'mkv' or digest(old.read_bytes()) == state.get('sha256'))):
                detail = f"成品未变，上次生成用时 {state.get('seconds', 0):.1f} 秒"
                emit('已跳过', 100, '成品已校验', output=str(old),
                     steps=[dict(name='检查成品', status='已复用', seconds=0, percent=100, detail=detail)])
                return
        have_source = sidecar or track or (job/'source.srt').exists()
        need_audio = not have_source and not (job/'audio.pcm').exists()
        need_track = track and not (job/'embedded.srt').exists()
        if args.delivery == 'mkv' or need_audio or need_track:
            unavailable = [tool for tool in ('ffmpeg', 'ffprobe') if check(tool)]
            if unavailable:
                raise RuntimeError('请安装或修复 FFmpeg，然后重新检测环境')
        names = ['读取原文'] if have_source else ['提取音频', '语音识别']
        if track:
            names.insert(0, '提取内挂字幕')
        reviews = {code: '自动校对' if len(targets) == 1 else 'Proofread · ' + code.upper() for code in targets}
        for target, review in reviews.items():
            names.extend([translation_step(target), review])
        names.append('导出校验')
        if args.delivery == 'mkv':
            names.append('封装 MKV')
        from subtitle_export import publish

        with Timeline(names) as clock:
            if track:
                sidecar = extract_track(video, track, job, clock)
            rows, detected = pipeline(video, sidecar, job, reviews, clock, library, detected, model_dir, ai)
            output = argparse.Namespace(**vars(args))
            output.source_language = detected
            output.languages = ','.join(dict.fromkeys('source' if code == detected else code for code in fields))
            note = ''
            if detected in fields and output.languages == 'source':
                note = '原文与译文语言相同，仅导出原文 · '
            out = publish(video, output, rows, clock, note)
            elapsed = round(time.monotonic()-clock.start, 3)
            atomic_json(stamp_path(detected), dict(output=str(out), file=identity(out), seconds=elapsed,
                                    sha256=digest(out.read_bytes()) if args.delivery != 'mkv' else None,
                                    steps=list(clock.steps.values()), count=len(rows)))
            clock.send('完成', f'{note}{len(rows)} 条 · {elapsed:.1f} 秒', output=str(out))
    finally:
        release_lock(lock)


def parser():
    p = argparse.ArgumentParser(prog='SubMintAI')
    p.add_argument('video')
    return add_options(p, require_output=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        run(parser().parse_args())
    except Exception as exc:
        emit('失败', 0, str(exc))
        sys.exit(1)
