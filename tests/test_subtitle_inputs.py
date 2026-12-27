import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from subtitle_inputs import LANGUAGES, LANGUAGE_NAMES, iso3, language_code, match_source, videos


class SubtitleInputs(unittest.TestCase):
    def test_whisper_sources(self):
        self.assertEqual(len(LANGUAGES), 100)
        self.assertEqual(LANGUAGES.keys(), LANGUAGE_NAMES.keys())
        self.assertEqual(LANGUAGES["ja"], "日语")
        for code in LANGUAGES:
            self.assertEqual(language_code(iso3(code)), code)
        for code, expected in {"haw": "haw", "yue": "yue", "jw": "jav", "eo": "epo", "bn": "ben"}.items():
            self.assertEqual(iso3(code), expected)

    def test_language_code(self):
        for code, expected in {"eng": "en", "fra": "fr", "fre": "fr", "ger": "de", "chi": "zh",
                               "fil": "fil", "jav": "jw", "jv": "jw", "pt": "pt"}.items():
            self.assertEqual(language_code(code), expected)
        for code in ("auto", "und", "end", "xx", "jp", "Eng", "en\n", "en-US", "E", "中国", "", None, []):
            with self.subTest(code=code), self.assertRaises(ValueError):
                language_code(code)

    def test_only_folder_discovery_skips_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root/"nested"
            folder.mkdir()
            outputs = [folder/name for name in ("film.FR-yue.SRT.MKV", "film.haw.ass.mkv", "film.fil-orig.ass.mkv",
                                                "film.zh-en.srt.mkv", "film.2.orig.srt.mkv",
                                                "film.translated-en.srt.mkv", "film.translated-fil-zh.ass.mkv",
                                                "film.1.translated-zh-en.srt.mkv", "film.fr-source.ass.mkv")]
            inputs = [folder/name for name in ("film.mkv", "film.srt.mkv", "film.cut.ass.mkv", "film.fr-haw.mov")]
            for file in inputs + outputs:
                file.touch()
            self.assertEqual(list(videos([root])), sorted(inputs))
            self.assertEqual(list(videos(outputs)), outputs)

    def test_translations_never_become_implicit_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / 'film.mp4'
            for code in ('en', 'fr', 'zh', 'ja', 'zh-en'):
                video.with_suffix(f'.translated-{code}.srt').touch()
            for source in ('auto', 'en', 'fr', 'zh', 'ja'):
                self.assertIsNone(match_source(video, source))
