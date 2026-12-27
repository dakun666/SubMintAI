"""Durable, sequential CLI jobs. Only the process that spawned a worker can stop it."""
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

from process_control import terminate_tree
from runtime_io import acquire_lock, atomic_json, release_lock
from subtitle_inputs import videos
from subtitle_job import worker_args
from subtitle_paths import ROOT

WORKER = Path(__file__).with_name('fast_subtitles.py')
CONTROL = ROOT / 'control' / 'cli'


def queue_path(name):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', name):
        raise ValueError('Use 1–64 letters, digits, underscores or hyphens for the queue name.')
    return CONTROL / ('queue-' + name + '.json')


def read(path, default):
    try:
        return json.loads(path.read_text('utf8'))
    except FileNotFoundError:
        return default


@contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = acquire_lock(path.with_suffix('.lock'))
    try:
        yield
    finally:
        release_lock(lock)


def plan(inputs, options):
    files = []
    for name in inputs:
        matches = list(videos([name]))
        if not matches:
            raise ValueError(f'No supported videos in {name}')
        files.extend(matches)
    files = list(dict.fromkeys(files))
    source = options.get('english')
    if (source or options.get('subtitle_track') is not None) and len(files) != 1:
        raise ValueError('An explicit subtitle file or track requires exactly one video.')
    opts = dict(options)
    for key in ('output', 'english', 'model_dir', 'library'):
        if opts.get(key):
            opts[key] = str(Path(opts[key]).expanduser().resolve())
    if source:
        check_source(opts['english'])
    return [dict(video=str(video), options=dict(opts, output=opts.get('output') or str(video.parent)),
                 status='pending') for video in files]


def check_source(path):
    if not Path(path).is_file() or Path(path).suffix.lower() not in ('.srt', '.ass'):
        raise ValueError('Expected an existing SRT or ASS source file.')


def edit(path, action, index=0, position=0, *, source=None, subtitle_track=None, transcribe=False, jobs=None):
    with locked(path):
        items = read(path, [])
        if action == 'add':
            known = {i['video'] for i in items if i['status'] != 'done'}
            items.extend(j for j in jobs if j['video'] not in known)
        elif action == 'clear':
            items.clear()
        elif not 1 <= index <= len(items):
            raise ValueError('Invalid queue index (numbering starts at 1).')
        elif action == 'remove':
            items.pop(index - 1)
        elif action == 'move':
            if not 1 <= position <= len(items):
                raise ValueError('Invalid destination position.')
            items.insert(position - 1, items.pop(index - 1))
        elif action == 'source':
            item = items[index - 1]
            if source:
                source = Path(source).expanduser().resolve()
                check_source(source)
            item['options'].update(english=str(source) if source else None,
                                   subtitle_track=subtitle_track, transcribe=transcribe)
            item['status'] = 'pending'
            item.pop('progress', None)
        else:
            raise ValueError('Unknown queue action')
        atomic_json(path, items)
        return items


def worker_events(job, stop):
    args = [sys.executable, '-u', str(WORKER), *worker_args(job['video'], job['options'])]
    child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             encoding='utf8', errors='replace', start_new_session=os.name == 'posix',
                             creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
    finished = threading.Event()

    def monitor():
        while not finished.wait(.2):
            if stop():
                if child.poll() is None and not terminate_tree(child.pid):
                    child.kill()
                break

    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        with child.stdout:
            for line in child.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and 'stage' in event:
                    yield event
        if child.wait() and not stop():
            raise RuntimeError(f'Worker exited with code {child.returncode}')
    finally:
        finished.set()
        watcher.join()
        if child.poll() is None:
            if not terminate_tree(child.pid):
                child.kill()
            child.wait()


def execute(items, emit, stop=lambda: False, save=lambda: None):
    for index, job in enumerate(items, 1):
        if stop():
            return 130
        if job['status'] == 'done':
            continue
        job['status'] = 'running'
        job.pop('progress', None)
        save()
        try:
            for event in worker_events(job, stop):
                job['progress'] = event
                save()
                emit(dict(index=index, video=job['video'], **event))
            if stop():
                job['status'] = 'paused'
                return 130
            if not job.get('progress', {}).get('output'):
                raise RuntimeError('Worker returned no output.')
            job['status'] = 'done'
        except KeyboardInterrupt:
            job['status'] = 'paused'
            return 130
        except (OSError, RuntimeError) as exc:
            job['status'] = 'failed'
            if job.get('progress', {}).get('stage') != '失败':
                job['progress'] = dict(stage='失败', message=str(exc))
                emit(dict(index=index, video=job['video'], **job['progress']))
        finally:
            save()
    return int(any(item['status'] == 'failed' for item in items))


def run_queue(path, emit):
    with locked(path):
        items = read(path, [])
        session = uuid.uuid4().hex
        running = path.with_suffix('.active')
        atomic_json(running, session)
        try:
            return execute(items, emit, lambda: read(path.with_suffix('.pause'), None) == session,
                           lambda: atomic_json(path, items))
        finally:
            atomic_json(running, None)


def pause(path):
    session = read(path.with_suffix('.active'), None)
    if not session:
        raise ValueError('Queue is not running.')
    atomic_json(path.with_suffix('.pause'), session)
