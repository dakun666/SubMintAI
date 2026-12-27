"""Claude SDK model metadata and local Claude/Gemini model candidates."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from ai_cli import model_id


def _ids(values):
    models = {}
    for value in values:
        try:
            if value:
                models[model_id(value)] = None
        except ValueError:
            continue
    return list(models)


def _settings(directory):
    try:
        data = json.loads((directory / 'settings.json').read_text(encoding='utf-8-sig'))
    except (ValueError, OSError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _claude_models(exe):
    # Send only the SDK initialization control message, never a user turn.
    request = {'type': 'control_request', 'request_id': 'models', 'request': {'subtype': 'initialize'}}
    try:
        with tempfile.TemporaryDirectory(prefix='submint-models-') as work:
            result = subprocess.run(
                [exe, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json',
                 '--verbose', '--tools', '', '--strict-mcp-config', '--no-session-persistence'],
                cwd=work, env=dict(os.environ, CLAUDE_CODE_SAFE_MODE='1'),
                input=json.dumps(request) + '\n', stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                encoding='utf8', errors='replace', timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode:
        return []
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
            response = event['response']
            if (event['type'] == 'control_response' and response['request_id'] == request['request_id']
                    and response['subtype'] == 'success'):
                models = response['response']['models']
                if isinstance(models, list):
                    return _ids(item.get('value') for item in models if isinstance(item, dict))
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return []


def _gemini_models(exe):
    # Read the installed npm package as text. Do not run JS or start an authenticated ACP session.
    modules = Path(exe).parent / 'node_modules'
    if os.name != 'nt' and not modules.is_dir():
        # Global npm installs link bin/gemini to lib/node_modules/@google/gemini-cli.
        try:
            modules = next((p for p in Path(exe).resolve().parents if p.name == 'node_modules'),
                           Path(exe).parent.parent / 'lib/node_modules')
        except (RuntimeError, OSError):
            return
    for root in (modules / '@google/gemini-cli/node_modules', modules):
        try:
            text = (root / '@google/gemini-cli-core/dist/src/config/models.js').read_text(encoding='utf8')
        except (ValueError, OSError):
            continue
        constants = dict(re.findall(r"""^export const (\w+)\s*=\s*['"]([^'"\r\n]+)['"]""", text, re.M))
        yield from (value for key, value in constants.items() if key.startswith('GEMINI_MODEL_ALIAS_'))
        valid = re.search(r'VALID_GEMINI_MODELS\s*=\s*new Set\(\[([^\]]*)\]', text)
        if valid:
            yield from (constants.get(key.strip()) for key in valid[1].split(','))
        return


def discover_with_source(provider, exe) -> tuple[list[str], str]:
    if provider == 'claude':
        if exe and (models := _claude_models(exe)):
            return models, 'cli'
        directory = Path(os.getenv('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')
        settings = _settings(directory)
        allowed = settings.get('availableModels')
        if isinstance(allowed, list):
            return _ids(allowed), 'local'
        env = settings.get('env')
        keys = ('ANTHROPIC_MODEL', 'ANTHROPIC_DEFAULT_SONNET_MODEL', 'ANTHROPIC_DEFAULT_OPUS_MODEL',
                'ANTHROPIC_DEFAULT_HAIKU_MODEL', 'ANTHROPIC_DEFAULT_FABLE_MODEL')
        values = [settings.get('model'), *(os.getenv(key) for key in keys)]
        if isinstance(env, dict):
            values.extend(env.get(key) for key in keys)
        return _ids(values), 'local'
    if provider == 'gemini':
        model = _settings(Path.home() / '.gemini').get('model')
        values = [os.getenv('GEMINI_MODEL'), model.get('name') if isinstance(model, dict) else None]
        if exe:
            values.extend(_gemini_models(exe))
        return _ids(values), 'local'
    return [], 'local'
