"""Language codes and video discovery shared by the desktop queue and CLI."""
import re
from pathlib import Path

FORMATS = ('.mp4', '.mkv', '.mov', '.avi', '.webm', '.m4v', '.ts', '.m2ts')
# Whisper tokenizer codes, without importing the inference runtime in the CLI.
LANGUAGE_NAMES = {
    'en': 'English', 'ja': 'Japanese', 'ko': 'Korean', 'fr': 'French', 'de': 'German',
    'es': 'Spanish', 'zh': 'Chinese', 'af': 'Afrikaans', 'sq': 'Albanian', 'am': 'Amharic',
    'ar': 'Arabic', 'hy': 'Armenian', 'as': 'Assamese', 'az': 'Azerbaijani', 'ba': 'Bashkir',
    'eu': 'Basque', 'be': 'Belarusian', 'bn': 'Bengali', 'bs': 'Bosnian', 'br': 'Breton',
    'bg': 'Bulgarian', 'my': 'Burmese', 'yue': 'Cantonese', 'ca': 'Catalan', 'hr': 'Croatian',
    'cs': 'Czech', 'da': 'Danish', 'nl': 'Dutch', 'et': 'Estonian', 'fo': 'Faroese',
    'fi': 'Finnish', 'gl': 'Galician', 'ka': 'Georgian', 'el': 'Greek', 'gu': 'Gujarati',
    'ht': 'Haitian Creole', 'ha': 'Hausa', 'haw': 'Hawaiian', 'he': 'Hebrew', 'hi': 'Hindi',
    'hu': 'Hungarian', 'is': 'Icelandic', 'id': 'Indonesian', 'it': 'Italian', 'jw': 'Javanese',
    'kn': 'Kannada', 'kk': 'Kazakh', 'km': 'Khmer', 'lo': 'Lao', 'la': 'Latin',
    'lv': 'Latvian', 'ln': 'Lingala', 'lt': 'Lithuanian', 'lb': 'Luxembourgish', 'mk': 'Macedonian',
    'mg': 'Malagasy', 'ms': 'Malay', 'ml': 'Malayalam', 'mi': 'Māori', 'mr': 'Marathi',
    'mn': 'Mongolian', 'mt': 'Maltese', 'ne': 'Nepali', 'no': 'Norwegian', 'nn': 'Norwegian Nynorsk',
    'oc': 'Occitan', 'ps': 'Pashto', 'fa': 'Persian', 'pl': 'Polish', 'pt': 'Portuguese',
    'pa': 'Punjabi', 'ro': 'Romanian', 'ru': 'Russian', 'sa': 'Sanskrit', 'sr': 'Serbian',
    'sn': 'Shona', 'sd': 'Sindhi', 'si': 'Sinhala', 'sk': 'Slovak', 'sl': 'Slovenian',
    'so': 'Somali', 'su': 'Sundanese', 'sw': 'Swahili', 'sv': 'Swedish', 'tl': 'Tagalog',
    'tg': 'Tajik', 'ta': 'Tamil', 'tt': 'Tatar', 'te': 'Telugu', 'th': 'Thai',
    'bo': 'Tibetan', 'tr': 'Turkish', 'tk': 'Turkmen', 'uk': 'Ukrainian', 'ur': 'Urdu',
    'uz': 'Uzbek', 'vi': 'Vietnamese', 'cy': 'Welsh', 'yi': 'Yiddish', 'yo': 'Yoruba',
}
LANGUAGES = dict(LANGUAGE_NAMES, en='英语', ja='日语', ko='韩语', fr='法语', de='德语', es='西班牙语', zh='中文')

# ISO 639-1 to 639-2/T. Whisper uses the older "jw" alias for Javanese.
_ISO3 = {
    'aa': 'aar', 'ab': 'abk', 'ae': 'ave', 'af': 'afr', 'ak': 'aka', 'am': 'amh', 'an': 'arg',
    'ar': 'ara', 'as': 'asm', 'av': 'ava', 'ay': 'aym', 'az': 'aze', 'ba': 'bak', 'be': 'bel',
    'bg': 'bul', 'bi': 'bis', 'bm': 'bam', 'bn': 'ben', 'bo': 'bod', 'br': 'bre', 'bs': 'bos',
    'ca': 'cat', 'ce': 'che', 'ch': 'cha', 'co': 'cos', 'cr': 'cre', 'cs': 'ces', 'cu': 'chu',
    'cv': 'chv', 'cy': 'cym', 'da': 'dan', 'de': 'deu', 'dv': 'div', 'dz': 'dzo', 'ee': 'ewe',
    'el': 'ell', 'en': 'eng', 'eo': 'epo', 'es': 'spa', 'et': 'est', 'eu': 'eus', 'fa': 'fas',
    'ff': 'ful', 'fi': 'fin', 'fj': 'fij', 'fo': 'fao', 'fr': 'fra', 'fy': 'fry', 'ga': 'gle',
    'gd': 'gla', 'gl': 'glg', 'gn': 'grn', 'gu': 'guj', 'gv': 'glv', 'ha': 'hau', 'he': 'heb',
    'hi': 'hin', 'ho': 'hmo', 'hr': 'hrv', 'ht': 'hat', 'hu': 'hun', 'hy': 'hye', 'hz': 'her',
    'ia': 'ina', 'id': 'ind', 'ie': 'ile', 'ig': 'ibo', 'ii': 'iii', 'ik': 'ipk', 'io': 'ido',
    'is': 'isl', 'it': 'ita', 'iu': 'iku', 'ja': 'jpn', 'jv': 'jav', 'jw': 'jav', 'ka': 'kat',
    'kg': 'kon', 'ki': 'kik', 'kj': 'kua', 'kk': 'kaz', 'kl': 'kal', 'km': 'khm', 'kn': 'kan',
    'ko': 'kor', 'kr': 'kau', 'ks': 'kas', 'ku': 'kur', 'kv': 'kom', 'kw': 'cor', 'ky': 'kir',
    'la': 'lat', 'lb': 'ltz', 'lg': 'lug', 'li': 'lim', 'ln': 'lin', 'lo': 'lao', 'lt': 'lit',
    'lu': 'lub', 'lv': 'lav', 'mg': 'mlg', 'mh': 'mah', 'mi': 'mri', 'mk': 'mkd', 'ml': 'mal',
    'mn': 'mon', 'mr': 'mar', 'ms': 'msa', 'mt': 'mlt', 'my': 'mya', 'na': 'nau', 'nb': 'nob',
    'nd': 'nde', 'ne': 'nep', 'ng': 'ndo', 'nl': 'nld', 'nn': 'nno', 'no': 'nor', 'nr': 'nbl',
    'nv': 'nav', 'ny': 'nya', 'oc': 'oci', 'oj': 'oji', 'om': 'orm', 'or': 'ori', 'os': 'oss',
    'pa': 'pan', 'pi': 'pli', 'pl': 'pol', 'ps': 'pus', 'pt': 'por', 'qu': 'que', 'rm': 'roh',
    'rn': 'run', 'ro': 'ron', 'ru': 'rus', 'rw': 'kin', 'sa': 'san', 'sc': 'srd', 'sd': 'snd',
    'se': 'sme', 'sg': 'sag', 'si': 'sin', 'sk': 'slk', 'sl': 'slv', 'sm': 'smo', 'sn': 'sna',
    'so': 'som', 'sq': 'sqi', 'sr': 'srp', 'ss': 'ssw', 'st': 'sot', 'su': 'sun', 'sv': 'swe',
    'sw': 'swa', 'ta': 'tam', 'te': 'tel', 'tg': 'tgk', 'th': 'tha', 'ti': 'tir', 'tk': 'tuk',
    'tl': 'tgl', 'tn': 'tsn', 'to': 'ton', 'tr': 'tur', 'ts': 'tso', 'tt': 'tat', 'tw': 'twi',
    'ty': 'tah', 'ug': 'uig', 'uk': 'ukr', 'ur': 'urd', 'uz': 'uzb', 've': 'ven', 'vi': 'vie',
    'vo': 'vol', 'wa': 'wln', 'wo': 'wol', 'xh': 'xho', 'yi': 'yid', 'yo': 'yor', 'za': 'zha',
    'zh': 'zho', 'zu': 'zul',
}
_SHORT = {long: short for short, long in _ISO3.items()}
_SHORT.update({
    'jv': 'jw', 'alb': 'sq', 'arm': 'hy', 'baq': 'eu', 'bur': 'my', 'chi': 'zh', 'cze': 'cs',
    'dut': 'nl', 'fre': 'fr', 'geo': 'ka', 'ger': 'de', 'gre': 'el', 'ice': 'is', 'mac': 'mk',
    'mao': 'mi', 'may': 'ms', 'per': 'fa', 'rum': 'ro', 'slo': 'sk', 'tib': 'bo', 'wel': 'cy',
})

EXPORTS = re.compile(
    r'\.(?:translated-[a-z]{2,3}(?:-[a-z]{2,3})?|[a-z]{2,3}-source|'
    r'(?:[a-z]{2,3}-)?(?:orig|' + '|'.join(LANGUAGES) + r'))\.(?:ass|srt)\.mkv\Z',
    re.I | re.ASCII)


def language_code(value):
    if (not isinstance(value, str) or value in ('und', 'end')
            or (value not in _ISO3 and not re.fullmatch('[a-z]{3}', value))):
        raise ValueError('Invalid language code')
    return _SHORT.get(value, value)


def iso3(code):
    return _ISO3.get(language_code(code), code)


def match_source(video, source_language):
    codes = {'auto': ('en', 'eng', 'orig'), 'en': ('en', 'eng'), 'zh': ('orig',)}.get(
        source_language, (source_language,))
    return next((path for code in codes for ext in ('srt', 'ass')
                 if (path := video.with_suffix(f'.{code}.{ext}')).is_file()), None)


def videos(paths):
    for path in map(Path, paths):
        folder = path.is_dir()
        files = sorted(path.rglob('*')) if folder else [path]
        for file in files:
            if folder and EXPORTS.search(file.name):
                continue
            if file.suffix.lower() in FORMATS and file.is_file():
                yield file.resolve()
