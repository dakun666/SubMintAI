"""Headless SubMintAI commands. Data and progress are emitted as UTF-8 JSON Lines."""
import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import cli_queue as queue
from ai_cli import MODELS as SUGGESTIONS, PROVIDERS, model_id
from dependency_check import check
from download_model import MODELS, download, download_folder
from fast_subtitles import add_options
from provider_models import catalog
from runtime_install import install_runtime
from runtime_io import atomic_json
from subtitle_library import load_library, validate_model

VERSION = '0.1.0'


def emit(data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def options_parser(command):
    command.add_argument('inputs', nargs='+', help='Video files or folders (recursive)')
    add_options(command)
    command.add_argument('--model', help='Name of a downloaded or imported Whisper model')
    command.add_argument('--glossary', help='Name of an imported glossary')
    return command


def parser():
    cli = argparse.ArgumentParser(prog='submint', description=__doc__, allow_abbrev=False)
    cli.add_argument('--version', action='version', version='%(prog)s ' + VERSION)
    commands = cli.add_subparsers(dest='command', required=True)
    options_parser(commands.add_parser('run', help='Process videos in order, reusing completed steps'))
    jobs = commands.add_parser('queue', help='Manage a persistent queue')
    jobs.add_argument('--name', default='default', help='Independent queue name')
    actions = jobs.add_subparsers(dest='action', required=True)
    options_parser(actions.add_parser('add', help='Append jobs with their own export options'))
    for action in ('list', 'run', 'pause', 'resume', 'clear'):
        actions.add_parser(action)
    for action in ('move', 'remove', 'source'):
        cmd = actions.add_parser(action)
        cmd.add_argument('index', type=int, help='1-based job index')
        if action == 'move':
            cmd.add_argument('position', type=int)
        if action == 'source':
            cmd.add_argument('source', nargs='?', help='Omit to restore automatic matching')
    commands.add_parser('doctor', help='Check FFmpeg, GPU and AI commands without signing in')
    setup = commands.add_parser('install', help='Install whisper.cpp or Windows FFmpeg/CUDA')
    setup.add_argument('component', choices=('ffmpeg','cuda','whisper-cpp'))
    setup.add_argument('--accept-nvidia-license', action='store_true', help='Accept the NVIDIA licenses listed in README')
    for kind in ('models', 'glossaries'):
        resource = commands.add_parser(kind, help='List or register local ' + kind)
        sub = resource.add_subparsers(dest='action', required=True)
        sub.add_parser('list')
        register = sub.add_parser('import')
        register.add_argument('path', type=Path)
        if kind == 'models':
            sub.add_parser('download').add_argument('name', choices=MODELS)
    commands.add_parser('ai-models', help='Query a CLI model catalog').add_argument('provider', choices=PROVIDERS)
    gui = commands.add_parser('gui', help='Launch the desktop interface')
    gui.add_argument('--ui-language', choices=('auto','zh','en'))
    gui.add_argument('paths', nargs='*')
    commands.add_parser('open-output', help='Open an existing output folder').add_argument('folder', type=Path)
    agent = commands.add_parser('mcp', help='Serve a local agent over MCP stdio')
    agent.add_argument('--root', type=Path, required=True, help='Allowed media directory')
    agent.add_argument('--model-dir', type=Path)
    agent.add_argument('--library', type=Path)
    agent.add_argument('--allow-translation', action='store_true', help='Allow sending subtitles to the AI CLI')
    agent.add_argument('--ai-cli', choices=PROVIDERS, default='codex')
    agent.add_argument('--ai-model', type=model_id, default='')
    return cli


def resources(kind):
    data = queue.read(queue.CONTROL / (kind + '.json'), {})
    if kind == 'models':
        for name in MODELS:
            folder = download_folder(name)
            if folder.is_dir():
                try:
                    data.setdefault(name, str(validate_model(folder)))
                except (OSError, ValueError):
                    continue
    return data


def register(kind, path):
    path = path.expanduser().resolve(strict=True)
    if kind == 'models':
        name = validate_model(path).name
    else:
        library = load_library(path)
        name = library['name']
        if 'language' in library:
            name += '@' + library['language']
    state = queue.CONTROL / (kind + '.json')
    with queue.locked(state):
        items = queue.read(state, {})
        items[name] = str(path)
        atomic_json(state, items)
    return dict(name=name, path=str(path))


def make_jobs(args):
    options = {key: value for key, value in vars(args).items()
               if key not in ('command','action','name','inputs','model','glossary')}
    for kind, alias, key in [('models', args.model, 'model_dir'), ('glossaries', args.glossary, 'library')]:
        if alias is not None:
            if options[key] is not None:
                raise ValueError(f'Choose a name or a path for {kind}, not both.')
            options[key] = resources(kind).get(alias)
            if not options[key]:
                raise ValueError(f'Unknown {kind} entry: {alias}')
    return queue.plan(args.inputs, options)


def main(argv=None):
    args = parser().parse_args(argv)
    command = args.command
    if command == 'mcp':
        from agent_server import serve
        sys.stdin.reconfigure(encoding='utf8')
        return serve(args, VERSION, emit)
    if command == 'gui':
        try:
            from subtitle_gui import main as gui
        except ImportError as exc:
            raise RuntimeError('Install the desktop dependencies with the full installer.') from exc
        return gui([sys.argv[0], *args.paths], args.ui_language)
    if command == 'open-output':
        folder = args.folder.resolve(strict=True)
        if not folder.is_dir():
            raise ValueError('Expected an output directory')
        if os.name == 'nt':
            os.startfile(folder)
        else:
            subprocess.run(['open' if sys.platform == 'darwin' else 'xdg-open', str(folder)], check=True)
        emit(dict(folder=str(folder)))
        return 0
    if command == 'run':
        return queue.execute(make_jobs(args), emit)
    if command == 'queue':
        path = queue.queue_path(args.name)
        if args.action in ('run', 'resume'):
            return queue.run_queue(path, emit)
        if args.action == 'pause':
            queue.pause(path)
            emit(dict(status='pause_requested'))
            return 0
        if args.action == 'list':
            jobs = queue.read(path, [])
        else:
            jobs = queue.edit(path, args.action, getattr(args, 'index', 0), getattr(args, 'position', 0),
                              getattr(args, 'source', None), make_jobs(args) if args.action == 'add' else None)
        emit(dict(queue=args.name, jobs=jobs))
    elif command == 'doctor':
        from gpu_info import detect
        status = {tool: check(tool) or 'ready' for tool in ('ffmpeg','ffprobe','cuda','whisper_cpp', *PROVIDERS)}
        devices = detect()
        guidance = {}
        if 'nvidia' in devices:
            guidance['nvidia'] = 'CTranslate2 · CUDA' + ('' if status['cuda'] == 'ready' else
                ' · submint install cuda --accept-nvidia-license' if os.name == 'nt' else ' · install cuBLAS 12 and cuDNN 9')
        for vendor, backend in [('amd', 'Vulkan'), ('apple', 'Metal')]:
            if vendor in devices:
                guidance[vendor] = 'ggml-* · ' + backend + ('' if status['whisper_cpp'] == 'ready' else
                                                            ' · submint install whisper-cpp')
        emit(dict(status, gpus=devices, recommendations=guidance))
    elif command == 'install':
        if args.component == 'whisper-cpp':
            from install_whisper_cpp import install
            path = install()
            result = check('whisper_cpp')
            emit(dict(path=str(path), checks={'whisper_cpp': result}))
            return int(bool(result))
        folder = install_runtime(args.component, accept_nvidia_license=args.accept_nvidia_license)
        checks = ('ffmpeg','ffprobe') if args.component == 'ffmpeg' else ('cuda',)
        result = subprocess_check(checks)
        emit(dict(path=str(folder), checks=result))
        return int(any(result.values()))
    elif command == 'ai-models':
        models, source = catalog(args.provider)
        if not models:
            models = SUGGESTIONS[args.provider]
            source = 'external' if args.provider == 'deepseek' else 'preset'
        emit(dict(provider=args.provider, models=models, source=source))
    elif args.action == 'list':
        data = dict(registered=resources(command))
        if command == 'models':
            data['downloadable'] = MODELS
        emit(data)
    else:
        emit(register(command, download(args.name) if args.action == 'download' else args.path))
    return 0


def subprocess_check(checks):
    # Re-resolve the newly installed paths in a fresh process, as the GUI does.
    data = json.loads(subprocess.check_output([sys.executable, str(Path(__file__).with_name('dependency_check.py'))]))
    return {key: data[key] for key in checks}


if __name__ == '__main__':
    sys.stderr.reconfigure(encoding='utf8')
    sys.stdout.reconfigure(encoding='utf8')
    if os.name == 'posix':
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        emit(dict(error=str(exc)))
        sys.exit(1)
