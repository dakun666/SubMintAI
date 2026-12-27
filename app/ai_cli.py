"""Fixed non-interactive commands. Send subtitle data only through stdin."""
import json
import os
import re
import shutil
import subprocess
from functools import cache
from pathlib import Path

PROVIDERS = {
    'codex': 'Codex CLI', 'claude': 'Claude Code', 'gemini': 'Gemini CLI',
    'cursor': 'Cursor CLI', 'opencode': 'OpenCode', 'deepseek': 'DeepSeek Harness',
}
MODELS = {
    'codex': ('gpt-6.2-sol', 'gpt-5.4', 'gpt-5-mini'),
    'claude': ('sonnet', 'opus', 'haiku'),
    'gemini': ('flash', 'pro', 'flash-lite'),
    'cursor': ('auto', 'composer-1', 'sonnet-4.5'),
    'opencode': ('deepseek/deepseek-v4-pro', 'openai/gpt-5.4', 'anthropic/claude-sonnet-4-6'),
    'deepseek': (),
}


def model_id(value):
    # Windows npm shims run through cmd.exe even when shell=False.
    if not isinstance(value, str) or (value and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/\[\]-]{0,127}', value)):
        raise ValueError('模型 ID 格式无效')
    return value


def executable(provider):
    if provider not in PROVIDERS:
        raise ValueError(provider)
    names = {'cursor': ('cursor-agent', 'agent'), 'deepseek': ('dsh',)}.get(provider, (provider,))
    for name in names:
        if os.name == 'nt':
            path = shutil.which(name + '.exe') or shutil.which(name + '.cmd')
        else:
            path = shutil.which(name)
        if path:
            return path
    return None


def command(provider, model):
    model = model_id(model)
    exe = executable(provider)
    if not exe:
        raise RuntimeError(f'请安装并登录 {PROVIDERS[provider]}，然后重新检测环境')
    selection = ['--model', model] if model else []
    if provider == 'codex':
        args = ['exec', '--skip-git-repo-check', '--ephemeral', '--sandbox', 'read-only']
        return [exe, *args, *(selection or ['--effort', 'low']), '-']
    if provider == 'claude':
        return [exe, '-p', '--output-format', 'text', '--tools', '', '--strict-mcp-config',
                '--no-session-persistence', *selection]
    if provider == 'gemini':
        return [exe, '--prompt', 'Return only the requested numbered lines.', '--output-format', 'text',
                '--policy', 'subtitle_policy.toml', *selection]
    if provider == 'cursor':
        return [exe, '-p', '--mode', 'ask', '--output-format', 'text', *selection]
    if provider == 'opencode':
        return [exe, 'run', '--format', 'json', *selection]
    if model:
        raise ValueError('DeepSeek Harness 仅支持在 DSH 中配置模型')
    return [exe, '--profile', 'headless', '--permission-mode', 'read-only', '--approval-policy', 'never', '-']


@cache
def opencode_config(exe):
    # OpenCode v2 renamed the permission key and changed the rule schema.
    version = subprocess.run([exe, '--version'], capture_output=True, timeout=15, encoding='utf8',
                             errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    major = re.search(r'(?<![\d.])([12])\.\d+\.', version.stdout)
    if version.returncode or not major:
        raise RuntimeError('无法识别 OpenCode 版本')
    if major[1] == '2':
        return {'permissions': [{'action': '*', 'resource': '*', 'effect': 'deny'}]}
    return {'permission': {'*': 'deny'}}


def prepare_workdir(provider, work, exe):
    if provider == 'gemini':
        shutil.copyfile(Path(__file__).with_name('subtitle_policy.toml'), Path(work) / 'subtitle_policy.toml')
    elif provider == 'opencode':
        (Path(work) / 'opencode.json').write_text(json.dumps(opencode_config(exe)), encoding='utf8')


def response_text(provider, stdout):
    if provider != 'opencode':
        return stdout
    parts = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if not isinstance(event, dict) or event.get('type') in ('error', 'tool_use'):
            raise ValueError('OpenCode 返回异常')
        if event.get('type') == 'text':
            part = event.get('part')
            if not isinstance(part, dict) or not isinstance(part.get('text'), str):
                raise ValueError('OpenCode 返回异常')
            parts.append(part['text'])
    return '\n'.join(parts)
