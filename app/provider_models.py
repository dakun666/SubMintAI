"""Read model catalogs without submitting a prompt or loading project configuration."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ai_cli import executable, model_id


def codex_models(text):
    data = json.loads(text)
    rows = data.get('models') if isinstance(data, dict) else data
    models = {}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict) or row.get('visibility', 'list') != 'list':
                continue
            try:
                if row.get('slug'):
                    models[model_id(row['slug'])] = None
            except ValueError:
                continue
    return list(models)


def discover(provider, exe) -> list[str]:
    option = {'cursor': ['--list-models'], 'opencode': ['models'], 'codex': ['debug', 'models']}.get(provider)
    if not exe or not option:
        return []
    try:
        with tempfile.TemporaryDirectory(prefix='submint-models-') as work:
            result = subprocess.run(
                [exe, *option], cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, encoding='utf8', errors='replace', timeout=15,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode:
        return []

    if provider == 'codex':
        try:
            return codex_models(result.stdout)
        except ValueError:
            return []

    models = {}
    for line in result.stdout.splitlines():
        line = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', '', line).strip()
        if provider == 'cursor':
            # Cursor prints "id - display name", sometimes with a default marker.
            match = re.fullmatch(r'(\S+)\s+-\s+.+', line)
            if not match or match[1].lower() in ('error', 'warn', 'warning', 'info', 'debug'):
                continue
            line = match[1]
        elif not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9]\S*', line) or line.partition('/')[0].isdigit():
            continue
        try:
            models[model_id(line)] = None
        except ValueError:
            continue
    return list(models)


def catalog(provider):
    exe = executable(provider)
    if provider in ('claude', 'gemini'):
        from configured_models import discover_with_source
        return discover_with_source(provider, exe)
    models = discover(provider, exe)
    if provider == 'codex' and not models:
        home = Path(os.getenv('CODEX_HOME') or Path.home() / '.codex')
        try:
            return codex_models((home / 'models_cache.json').read_text('utf-8-sig')), 'cache'
        except (OSError, ValueError):
            pass
    return models, 'cli'


if __name__ == '__main__':
    models, source = catalog(sys.argv[1])
    print(json.dumps(dict(models=models, source=source)))
