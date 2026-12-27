"""One subtitle task per Model Context Protocol stdio connection."""
import json
from pathlib import Path
import sys
import threading

from cli_queue import execute, plan
from subtitle_inputs import LANGUAGES
from subtitle_library import load_library

VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
DESCRIPTIONS = {
    'generate': 'Start one video. Paths are relative to the media root. en means original only.',
    'status': 'Read the latest task state and progress, including the finished output path.',
    'pause': 'Request a pause. Poll status before resuming.',
    'resume': 'Resume the paused task or retry a failed task.',
}


class Session:
    def __init__(self, args):
        self.args = args
        self.root = args.root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError('Expected an existing media directory.')
        self.stop = threading.Event()
        self.thread = None
        self.job = None
        languages = ['en', 'bilingual', 'bilingual-en'] if args.allow_translation else ['en']
        if args.allow_translation and args.library:
            target = load_library(args.library).get('language', 'zh')
            if target not in ('zh', 'en'):
                languages.append('bilingual-' + target)
        self.properties = {
            'video': {'type': 'string'}, 'source_subtitles': {'type': 'string'}, 'output': {'type': 'string'},
            'language': {'type': 'string', 'enum': languages},
            'format': {'type': 'string', 'enum': ['ass', 'srt']},
            'delivery': {'type': 'string', 'enum': ['standalone', 'mkv']},
            'source_language': {'type': 'string', 'enum': ['auto', *LANGUAGES]},
        }

    def tools(self):
        return [dict(name=name, description=desc, inputSchema=dict(
            type='object', properties=self.properties if name == 'generate' else {},
            required=['video'] if name == 'generate' else [], additionalProperties=False))
            for name, desc in DESCRIPTIONS.items()]

    def path(self, value):
        path = (self.root / value).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('Path outside the media directory.')
        return str(path)

    def prepare(self, params):
        if 'video' not in params:
            raise ValueError('Missing video.')
        for key, value in params.items():
            if (key not in self.properties or not isinstance(value, str) or not value
                    or value not in self.properties[key].get('enum', [value])):
                raise ValueError(f'Invalid or disabled option: {key}')
        video = self.path(params.pop('video'))
        if not Path(video).is_file():
            raise ValueError('Expected one existing video.')
        if 'source_subtitles' in params:
            params['english'] = self.path(params.pop('source_subtitles'))
        if 'output' in params:
            params['output'] = self.path(params['output'])
        job, = plan([video], dict(params, ai_cli=self.args.ai_cli, ai_model=self.args.ai_model,
                                  model_dir=self.args.model_dir, library=self.args.library))
        return dict(job, root=str(self.root))

    def call(self, name, params):
        if name not in DESCRIPTIONS or not isinstance(params, dict) or (params and name != 'generate'):
            raise ValueError('Unknown tool or invalid arguments.')
        running = self.thread and self.thread.is_alive()
        if name == 'pause':
            if not running:
                raise ValueError('No active task.')
            self.stop.set()
        if name in ('generate', 'resume'):
            if running:
                raise ValueError('Another task is still running.')
            if name == 'generate':
                self.job = self.prepare(params.copy())
            elif not self.job or self.job['status'] not in ('paused', 'failed'):
                raise ValueError('No paused or failed task.')
            self.stop.clear()
            self.job.update(status='pending', progress=None)
            self.thread = threading.Thread(target=self.run)
            self.thread.start()
        if not self.job:
            return dict(status='idle')
        return dict(status=self.job['status'], progress=self.job.get('progress'))

    def run(self):
        if execute([self.job], lambda event: None, self.stop.is_set) == 130:
            self.job['status'] = 'paused'

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join()


def serve(args, version, emit):
    session = Session(args)
    try:
        for line in sys.stdin:
            try:
                req = json.loads(line)
            except ValueError:
                emit(dict(jsonrpc='2.0', id=None, error=dict(code=-32700, message='Parse error')))
                continue
            if not isinstance(req, dict) or req.get('jsonrpc') != '2.0' or not isinstance(req.get('method'), str):
                emit(dict(jsonrpc='2.0', id=None, error=dict(code=-32600, message='Invalid request')))
                continue
            if 'id' not in req:
                continue
            reply = dict(jsonrpc='2.0', id=req['id'])
            method, params = req['method'], req.get('params', {})
            if not isinstance(params, dict):
                reply['error'] = dict(code=-32602, message='Invalid params')
            elif method == 'initialize':
                protocol = params.get('protocolVersion')
                reply['result'] = dict(protocolVersion=protocol if protocol in VERSIONS else VERSIONS[0],
                                       capabilities=dict(tools={}), serverInfo=dict(name='SubMintAI', version=version))
            elif method == 'ping':
                reply['result'] = {}
            elif method == 'tools/list':
                reply['result'] = dict(tools=session.tools())
            elif method == 'tools/call':
                try:
                    result = session.call(params.get('name'), params.get('arguments', {}))
                    message, failed = json.dumps(result, ensure_ascii=False), False
                except (ValueError, OSError, RuntimeError, TypeError) as exc:
                    message, failed = str(exc), True
                reply['result'] = dict(content=[dict(type='text', text=message)], isError=failed)
            else:
                reply['error'] = dict(code=-32601, message='Unknown method')
            emit(reply)
    finally:
        session.close()
    return 0
