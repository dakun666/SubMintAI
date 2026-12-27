"""Task options shared by desktop, CLI and worker without loading Qt or inference."""
import argparse
from pathlib import Path

from ai_cli import PROVIDERS, model_id
from subtitle_inputs import LANGUAGES, language_code
from subtitle_paths import DEFAULT_FONT

DEFAULT_AI = ('codex', '')
OUTPUTS = {'en': ('source',), 'bilingual': ('source', 'zh'), 'bilingual-en': ('source', 'en'), 'zh': ('zh',)}
POSITIONS = dict(zip(('bottom-left', 'bottom-center', 'bottom-right', 'middle-left', 'middle-center',
                      'middle-right', 'top-left', 'top-center', 'top-right'), range(1, 10)))


def output_mode(value):
    if value in OUTPUTS:
        return value
    if not value.startswith('bilingual-'):
        raise ValueError('Expected en, bilingual or bilingual-<language code>')
    code = language_code(value.removeprefix('bilingual-'))
    return 'bilingual' if code == 'zh' else 'bilingual-' + code


def output_fields(mode):
    if mode in OUTPUTS:
        return OUTPUTS[mode]
    return ('source', mode.removeprefix('bilingual-'))


def language_selection(value):
    codes = [part.strip(' \t') for part in value.split(',')]
    if not 1 <= len(codes) <= 2 or not all(codes):
        raise argparse.ArgumentTypeError('Choose one or two comma-separated languages, e.g. source,zh or zh,en')
    try:
        fields = [code if code == 'source' else language_code(code) for code in codes]
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Use source or a lowercase language code such as zh, en or fr') from exc
    if len(set(fields)) != len(fields):
        raise argparse.ArgumentTypeError('Choose each language only once')
    return ','.join(fields)


def positive_size(value):
    size = int(value)
    if not 1 <= size <= 300:
        raise argparse.ArgumentTypeError('字号范围 1–300')
    return size


def margin_size(value):
    margin = int(value)
    if not 0 <= margin <= 500:
        raise argparse.ArgumentTypeError('边距范围 0–500')
    return margin


def track_index(value):
    index = int(value)
    if index < 0:
        raise argparse.ArgumentTypeError('Expected a non-negative stream index from submint tracks')
    return index


def add_source_options(p, *, positional=False):
    group = p.add_mutually_exclusive_group()
    if positional:
        group.add_argument('english', nargs='?', metavar='PATH', help='Omit all source options for automatic matching')
    else:
        group.add_argument('--source-subtitles', '--english', dest='english', metavar='PATH',
                           help='Use an external SRT or ASS file for one video')
    group.add_argument('--subtitle-track', type=track_index, metavar='INDEX',
                       help='Use an embedded text track by its global stream index (submint tracks VIDEO)')
    group.add_argument('--transcribe', action='store_true', help='Ignore existing subtitles and use speech recognition')


def add_options(p, require_output=False):
    p.add_argument('--output', required=require_output, help='Destination folder (default: next to each input)')
    add_source_options(p)
    p.add_argument('--source-language', choices=['auto', *LANGUAGES], default='auto')
    p.add_argument('--model-dir', type=Path)
    p.add_argument('--ai-cli', choices=PROVIDERS, default=DEFAULT_AI[0],
                   help='CLI for translation and proofreading (default: codex)')
    p.add_argument('--ai-model', type=model_id, default='', help='Model ID (omit for CLI default, configure DeepSeek Harness in DSH)')
    p.add_argument('--library', type=Path)
    p.add_argument('--format', choices=['ass', 'srt'], default='ass')
    p.add_argument('--delivery', choices=('standalone', 'mkv'), default='standalone')
    content = p.add_mutually_exclusive_group()
    content.add_argument('--languages', type=language_selection, metavar='LANG[,LANG]',
                         help='Choose one or two lines in order, e.g. source (default), en, source,zh or zh,en')
    content.add_argument('--language', type=output_mode, metavar='{en,zh,bilingual,bilingual-CODE}',
                         help='Legacy en means original, zh means Chinese, bilingual adds Chinese, bilingual-CODE adds another language')
    p.add_argument('--font', default=DEFAULT_FONT)
    p.add_argument('--en-font', '--translation-font', default=DEFAULT_FONT)
    p.add_argument('--font-size', type=positive_size, default=48)
    p.add_argument('--en-font-size', '--translation-font-size', type=positive_size, default=32)
    p.add_argument('--position', choices=POSITIONS, default='bottom-center')
    p.add_argument('--margin', type=margin_size, default=40)
    return p


def worker_args(video, options):
    args = [str(video)]
    for key, value in options.items():
        if value is None or value is False:
            continue
        flag = '--' + key.replace('_', '-')
        if value is True:
            args.append(flag)
            continue
        text = str(value)
        if text.startswith('-'):
            args.append(f'{flag}={text}')
        else:
            args.extend((flag, text))
    return args
