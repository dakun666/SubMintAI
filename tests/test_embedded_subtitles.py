"""Check track ranking and extraction on local synthetic media."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pysubs2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from embedded_subtitles import Track, choose, extract, parse_tracks, probe, probe_args
from subtitle_paths import FF


class EmbeddedSubtitles(unittest.TestCase):
    def test_audio_language_plain_dialogue_and_defaults(self):
        streams = [
            dict(codec_type='audio', tags=dict(language='ENG')),
            dict(codec_type='audio', tags=dict(language='fre')),
            dict(index=2, codec_type='subtitle', codec_name='ass', tags=dict(language='fr'),
                 disposition=dict(default=1)),
            dict(index=3, codec_type='subtitle', codec_name='subrip', tags=dict(language='eng', title='English SDH'),
                 disposition=dict(default=1)),
            dict(index=4, codec_type='subtitle', codec_name='subrip', tags=dict(language='en-US')),
            dict(index=5, codec_type='subtitle', codec_name='subrip', tags=dict(language='eng'),
                 disposition=dict(hearing_impaired=1)),
        ]
        tracks = parse_tracks(json.dumps(dict(streams=streams)).encode())
        self.assertEqual([t.sdh for t in tracks], [False, True, False, True])
        self.assertEqual(choose(tracks, 'auto').index, 4)
        self.assertEqual(choose(tracks, 'fr').index, 2)
        self.assertEqual(choose(tracks, 'fr', 3).index, 3)
        self.assertIsNone(choose(tracks, 'ja'))
        self.assertEqual(choose(tracks[1::2], 'auto').index, 3)
        untagged = [Track(i, 'auto', 'ass', default=i != 1) for i in (3, 2, 1)]
        self.assertEqual(choose(untagged, 'auto').index, 2)
        self.assertIsNone(choose(untagged, 'en'))

    def test_forced_and_bitmap_tracks_never_selected_implicitly(self):
        streams = [
            dict(index=0, codec_type='subtitle', codec_name='ass', disposition=dict(forced=1)),
            dict(index=1, codec_type='subtitle', codec_name='subrip', tags=dict(title='English_Forced')),
            dict(index=2, codec_type='subtitle', codec_name='hdmv_pgs_subtitle', disposition=dict(default=1)),
        ]
        tracks = parse_tracks(json.dumps(dict(streams=streams)).encode())
        self.assertIsNone(choose(tracks, 'auto'))
        self.assertEqual(choose(tracks, 'auto', 0), tracks[0])
        with self.assertRaisesRegex(ValueError, '文本字幕'):
            choose(tracks, 'auto', 2)
        for bad in (False, -1, 3, '0'):
            with self.assertRaisesRegex(ValueError, '不存在'):
                choose(tracks, 'auto', bad)

    def test_metadata_and_local_inputs(self):
        stream = dict(index=1, codec_type='subtitle', codec_name='webvtt',
                      tags=dict(language='und', title='Line\n\t\u202e' + 'x'*200))
        raw = json.dumps({'streams': [stream], 'format': {'duration': 'N/A'}}).encode()
        track, = parse_tracks(raw)
        self.assertTrue(track.title.isprintable())
        self.assertLessEqual(len(track.title), 100)
        self.assertEqual((track.duration, track.language), (0, 'auto'))
        self.assertEqual(parse_tracks(b'{"streams":[]}'), [])
        for broken in (b'invalid', b'{}', b'{"streams":null}', b'{"streams":[null]}',
                       b'{"streams":[{"index":-1,"codec_type":"subtitle"}]}'):
            with self.assertRaisesRegex(RuntimeError, '无法读取'):
                parse_tracks(broken)
        args = probe_args(Path('test.mkv'))
        self.assertEqual(args[args.index('-protocol_whitelist')+1], 'file')
        self.assertNotIn('hls', args[args.index('-format_whitelist')+1])
        with patch('embedded_subtitles.subprocess.check_output', side_effect=subprocess.TimeoutExpired('probe', 10)):
            with self.assertRaisesRegex(RuntimeError, '无法读取'):
                probe('test.mkv')

    def test_real_text_tracks_and_cache_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            captions = root / 'source.srt'
            captions.write_text('1\n00:00:00,200 --> 00:00:00,840\n早上好。\n', 'utf8')
            for suffix, codec in (('mkv', 'subrip'), ('mkv', 'ass'), ('mp4', 'mov_text')):
                with self.subTest(codec=codec):
                    video = root / (codec + '.' + suffix)
                    subprocess.run([FF, '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'color=size=160x90:d=1',
                                    '-i', captions, '-map', '0:v', '-map', '1:s', '-c:v', 'mpeg4', '-c:s', codec,
                                    '-metadata:s:s:0', 'language=zho', video], check=True)
                    track, = probe(video)
                    self.assertEqual((track.codec, track.language, track.index), (codec, 'zh', 1))
                    job = root / codec
                    job.mkdir()
                    report = Mock()
                    path = extract(video, track, job, report)
                    self.assertEqual(path, job / 'embedded.srt')
                    self.assertEqual(report.call_args.args, (track.duration, track.duration))
                    original = path.read_bytes()
                    cue, = pysubs2.load(str(path), encoding='utf8')
                    self.assertEqual((cue.start, cue.end, cue.plaintext), (200, 840, '早上好。'))
                    with patch('embedded_subtitles.run_progress', side_effect=AssertionError):
                        report.reset_mock()
                        self.assertEqual(extract(video, track, job, report), path)
                        report.assert_not_called()
                    path.write_bytes(original.replace('早'.encode(), '晚'.encode()))
                    self.assertEqual(extract(video, track, job, report).read_bytes(), original)

    def test_no_partial_cache_on_extraction_or_timing_failure(self):
        def invalid(cmd, *_):
            Path(cmd[-1]).write_text('1\n00:00:01,000 --> 00:00:00,000\nHello\n', 'utf8')

        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            for failure, error in ((RuntimeError('interrupted'), RuntimeError), (invalid, ValueError)):
                with patch('embedded_subtitles.run_progress', side_effect=failure), self.assertRaises(error):
                    extract(Path('input.mkv'), Track(1, 'en', 'subrip'), job, Mock())
                self.assertEqual(list(job.iterdir()), [])
