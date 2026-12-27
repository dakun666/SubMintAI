"""Strictly local, data-only domain dictionaries and Whisper model folders."""
import json
from pathlib import Path

from subtitle_inputs import language_code


def ggml_model(path):
    if not path:
        return None
    files = list(Path(path).glob('ggml-*.bin'))
    if not files:
        return None
    if len(files) > 1 or (Path(path) / 'model.bin').exists():
        raise ValueError('Use a separate folder for each Whisper model.')
    return files[0]


def validate_model(path):
    path = Path(path).resolve()
    if ggml := ggml_model(path):
        if not ggml.is_file() or ggml.stat().st_size <= 4:
            raise ValueError('Incomplete whisper.cpp model')
        with ggml.open('rb') as stream:
            if stream.read(4) != b'lmgg':
                raise ValueError('Invalid whisper.cpp GGML model')
        return path
    for name in ('model.bin', 'config.json', 'tokenizer.json'):
        file = path / name
        if not file.is_file() or not file.stat().st_size:
            raise ValueError(f'请选择完整的 CTranslate2 Whisper 模型目录，缺少 {name}')
    for name in ('config.json', 'tokenizer.json'):
        if not isinstance(json.loads((path / name).read_text('utf-8-sig')), dict):
            raise ValueError(f'模型配置格式错误 {name}')
    return path


def _unique(items):
    data = {}
    for key, value in items:
        if key in data:
            raise ValueError(f'术语库含重复键 {key[:50]}')
        data[key] = value
    return data


def load_library(path):
    path = Path(path)
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError('单个术语库应小于 8 MB')
    data = json.loads(path.read_text('utf-8-sig'), object_pairs_hook=_unique)
    fields = ('name', 'language', 'domain', 'terms', 'phrases', 'hotwords', 'context', 'review_prefixes')
    if not isinstance(data, dict) or set(data).difference(fields):
        raise ValueError('需要 JSON 对象，仅支持 ' + '、'.join(fields))

    def valid(text, limit, *, allow_pipe=False):
        return (isinstance(text, str) and 0 < len(text) <= limit and text == text.strip()
                and text.isprintable() and (allow_pipe or '|' not in text))

    if 'language' in data:
        data['language'] = language_code(data['language'])
    if 'domain' in data and not valid(data['domain'], 40):
        raise ValueError('domain 需要不超过 40 个字符的单行标签')
    if 'context' in data and not valid(data['context'], 1000, allow_pipe=True):
        raise ValueError('context 需要不超过 1000 个字符的单行背景说明')
    prefixes = data.get('review_prefixes', [])
    if not isinstance(prefixes, list) or len(prefixes) > 32 or not all(valid(p, 60, allow_pipe=True) for p in prefixes):
        raise ValueError('review_prefixes 最多包含 32 个单行前缀，每个不超过 60 个字符')
    if not valid(data.get('name'), 80):
        raise ValueError('术语库缺少有效的 name')
    for field in ('terms', 'phrases'):
        table = data.setdefault(field, {})
        if not isinstance(table, dict) or not all(valid(k, 300) and valid(v, 300) for k,v in table.items()):
            raise ValueError(f'{field} 需要原文到目标语言的单行文本映射，最长 300 个字符')
    words = data.setdefault('hotwords', [])
    if not isinstance(words, list) or not all(valid(w, 60) for w in words) or len(' '.join(words)) > 240:
        raise ValueError('hotwords 需要短词列表，总长度不超过 240 字符')
    if not (data.get('language') or words or data['terms'] or data['phrases'] or data.get('context') or prefixes):
        raise ValueError('术语库为空')
    return data
