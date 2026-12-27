"""Strictly local, data-only domain dictionaries and CTranslate2 model folders."""
import json
from pathlib import Path

F1_LIBRARY = Path(__file__).resolve().parents[1] / 'libraries/f1.json'


def validate_model(path):
    path = Path(path).resolve()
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
    if not isinstance(data, dict) or set(data) - {'name', 'domain', 'terms', 'phrases', 'hotwords'}:
        raise ValueError('需要 JSON 对象，仅支持 name、domain、terms、phrases、hotwords')

    def valid(text, limit):
        return (isinstance(text, str) and 0 < len(text) <= limit and text == text.strip()
                and text.isprintable() and '|' not in text)

    if data.get('domain', 'general') not in ('general','f1'):
        raise ValueError('domain 仅支持 general 和 f1')
    if not valid(data.get('name'), 80):
        raise ValueError('术语库缺少有效的 name')
    for field in ('terms', 'phrases'):
        table = data.setdefault(field, {})
        if not isinstance(table, dict) or not all(valid(k, 300) and valid(v, 300) for k,v in table.items()):
            raise ValueError(f'{field} 需要原文到中文的单行文本映射，最长 300 个字符')
    words = data.setdefault('hotwords', [])
    if not isinstance(words, list) or not all(valid(w, 60) for w in words) or len(' '.join(words)) > 240:
        raise ValueError('hotwords 需要短词列表，总长度不超过 240 字符')
    if not (words or data['terms'] or data['phrases']):
        raise ValueError('术语库为空')
    return data
