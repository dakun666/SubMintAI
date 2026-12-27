import os
import sys
import tempfile
import numpy as np
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from fast_asr import cached_language, RATE, _audio, _cues, _tokens, _readable, _recover_gaps, _short_gap, transcribe


class SubtitleCues(unittest.TestCase):
    def test_missing_model(self):
        with patch("fast_asr.MODEL", None), self.assertRaisesRegex(ValueError, "请先下载或导入识别模型，或指定原文字幕"):
            list(transcribe(None, Path("."), Mock()))

    @patch.object(os, 'environ', dict(os.environ, OMP_NUM_THREADS=''))
    @patch('os.cpu_count', return_value=16)
    def test_custom_model_and_hotword_cache(self, _cores):
        audio = [(0, np.zeros(RATE), 1)]
        model = Mock()
        segments = [SimpleNamespace(start=0, end=.3, words=None, text="Silverstone", no_speech_prob=.95),
                    SimpleNamespace(start=.4, end=1, words=None, text="Radio!", no_speech_prob=.01)]
        model.transcribe.return_value = (segments, SimpleNamespace(language="en"))
        with tempfile.TemporaryDirectory() as tmp, patch("fast_asr._audio", return_value=audio), \
                patch("ctranslate2.get_cuda_device_count", return_value=0), \
                patch("ctranslate2.get_supported_compute_types", return_value={"int8"}), \
                patch("faster_whisper.WhisperModel", return_value=model) as load:
            job = Path(tmp)
            weights = job / "model.bin"
            weights.write_bytes(b"small")
            def run(hints):
                return list(transcribe(None, job, Mock(), model_dir=job, hotwords=hints))
            rows = run("Silverstone")
            self.assertEqual(rows[0]["language"], "en")
            self.assertEqual(cached_language(job), "en")
            self.assertEqual([r["text"] for r in rows], ["Radio!"])
            self.assertEqual(run("Silverstone"), rows)
            load.assert_called_once_with(str(job), device="cpu", cpu_threads=6, compute_type="int8", local_files_only=True)
            run("Silverstone DRS")
            weights.write_bytes(b"larger model")
            run("Silverstone DRS")
            self.assertEqual([c.kwargs["hotwords"] for c in model.transcribe.call_args_list],
                             ["Silverstone", "Silverstone DRS", "Silverstone DRS"])

    def test_short_gap_retry_only_when_speech(self):
        model = Mock()
        word = SimpleNamespace(start=3, end=4, word='One *** two.')
        seg = SimpleNamespace(words=[word], avg_logprob=-.4, compression_ratio=1, no_speech_prob=.1)
        model.transcribe.side_effect = [([], None), ([seg], None)]
        signal = np.zeros(20 * RATE)
        with patch('faster_whisper.vad.get_speech_timestamps', side_effect=[[], [{}]]):
            self.assertFalse(list(_short_gap(signal, model, 7, 11, hotwords="DRS")))
            model.transcribe.assert_not_called()
            self.assertEqual(list(_short_gap(signal, model, 7, 11, hotwords="DRS"))[0]['text'], 'One [bleep] two.')
            self.assertTrue(all(c.kwargs["hotwords"] == "DRS" for c in model.transcribe.call_args_list))
            self.assertEqual([len(c.args[0]) for c in model.transcribe.call_args_list], [16*RATE, 9*RATE])

    def test_language_reuse_and_gpu_fallback(self):
        audio = [(i*RATE, np.zeros(RATE), 2) for i in range(2)]
        segment = SimpleNamespace(start=0, end=1, words=None, text='今日 は。')
        cpu = Mock()
        cpu.transcribe.return_value = ([segment], SimpleNamespace(language='ja'))
        gpu = Mock()
        gpu.transcribe.side_effect = RuntimeError("cublas not found")
        with patch('fast_asr._audio', return_value=audio), patch('fast_asr.MODEL') as model, \
                patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='0')), patch('fast_asr.check', return_value=''), \
                patch('ctranslate2.get_supported_compute_types', return_value={'int8'}), \
                patch('faster_whisper.WhisperModel', side_effect=[gpu, cpu]) as load, \
                patch('fast_asr.atomic_json'), patch.object(Path, 'exists', return_value=False):
            (model / 'model.bin').stat.return_value.st_mtime_ns = 42
            rows = list(transcribe(None, Path('.'), Mock()))
            self.assertEqual([r['text'] for r in rows], ['今日は。', '今日は。'])
            self.assertEqual([c.kwargs['language'] for c in cpu.transcribe.call_args_list], [None, 'ja'])
            self.assertEqual(load.call_args.kwargs['compute_type'], 'int8')
            self.assertEqual(load.call_args_list[0].kwargs['cpu_threads'], 0)

    def test_forced_cpu_without_int8(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='1', OMP_NUM_THREADS='2')), \
                patch('fast_asr.check', side_effect=AssertionError), \
                patch('ctranslate2.get_supported_compute_types', return_value={'float32'}), \
                patch('fast_asr._audio',return_value=[(0,np.zeros(RATE),1)]), \
                patch('faster_whisper.WhisperModel') as load:
            job = Path(tmp)
            (job/'model.bin').touch()
            segment = SimpleNamespace(start=0, end=1, words=None, text='Hello.')
            load.return_value.transcribe.return_value = ([segment], SimpleNamespace(language='en'))
            list(transcribe(None, job, Mock(), model_dir=job))
            load.assert_called_once_with(str(job), device='cpu', cpu_threads=0, compute_type='float32', local_files_only=True)

    def test_decoder_loop_keeps_commentary_and_radio(self):
        text = 'to the party.' + ' La,' * 24 + ' Lap 57.'
        words = [SimpleNamespace(start=0, end=1, word=w) for w in text.split()]
        seg = SimpleNamespace(text=text, words=words, start=0, end=1)
        self.assertEqual(list(_tokens([seg]))[0][2].strip(), 'to the party. … Lap 57.')
        seg.text = 'Box, box, box.'
        self.assertEqual(list(_tokens([seg]))[0][2].strip(), seg.text)

    def test_radio_gap_only_keeps_words_inside(self):
        model = Mock()
        words = [SimpleNamespace(start=i, end=i+.5, word=' '+s) for i,s in enumerate(
            ['before','before','before','before','behind','the','safety','car','after'])]
        model.transcribe.return_value = ([SimpleNamespace(words=words, avg_logprob=-.4,
                                                          compression_ratio=1)],None)
        cues = [dict(start=0,end=4,text='Before'),dict(start=8,end=11,text='After')]
        with patch('faster_whisper.vad.get_speech_timestamps', return_value=[{}]):
            result = list(_recover_gaps(cues, np.zeros(11*RATE),model))
        self.assertEqual(result[1], dict(start=4,end=8,text='behind the safety car'))

    def test_extraction_progress_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            progress = Mock()
            def extract(command, total, report, stage, message):
                Path(command[-1]).write_bytes(bytes(RATE*2))
                for done in (0, .5, total):
                    report(stage, done=done, total=total)
            with patch('fast_asr.subprocess.check_output', return_value=b'1.0') as probe, \
                    patch('fast_asr.run_progress', side_effect=extract) as run:
                for _ in range(2):
                    rows = list(_audio(Path('race.mp4'), job, progress))
                    self.assertEqual(len(rows[0][1]), RATE)
                probe.assert_called_once()
                run.assert_called_once()
                progress.assert_called_with(1, 1, True)

    def test_all_samples_used_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            signal = np.arange(RATE*530, dtype='<i2')
            signal.tofile(path/'audio.pcm')
            with patch('fast_asr._cut',return_value=RATE*451+3):
                clips = list(_audio(None, path, None))
            self.assertEqual(clips[1][0], RATE*451+3)
            combined = np.concatenate([a for _,a,_ in clips])
            np.testing.assert_array_equal((combined*32768).astype('<i2'), signal)

    def test_gap_and_readability(self):
        model = Mock()
        word = SimpleNamespace(start=1, end=2, word='Box now.')
        seg = SimpleNamespace(start=1, end=2, words=[word], text=word.word, no_speech_prob=.1,
                              avg_logprob=-.5, compression_ratio=1)
        model.transcribe.return_value = ([seg], None)
        rows = [dict(start=0,end=2,text='Radio.'),dict(start=10,end=10.2,text='Yes.')]
        result = list(_readable(_recover_gaps(rows,bytes(12*RATE),model,hotwords="DRS"),12))
        self.assertEqual(model.transcribe.call_args.kwargs["hotwords"], "DRS")
        self.assertEqual([row['start'] for row in result],[0,3,10])
        self.assertAlmostEqual(result[-1]['end'],11.2)
        self.assertEqual(result[1]['text'],'Box now.')

    def test_breaks_and_late_words(self):
        words = [SimpleNamespace(start=s, end=e, word=t) for s, e, t in [
            (0, 1, " Front"), (1, 2, " wing!"), (1.95, 3, " Box"),
            (4, 5, " Now."), (5, 5, " Go!"),
        ]]
        seg = SimpleNamespace(text=" Front wing! Box Now. Go!", words=words)
        self.assertEqual(list(_cues(_tokens([seg]), 5)), [
            dict(start=0, end=2, text="Front wing!"),
            dict(start=2, end=3, text="Box"),
            dict(start=4, end=5, text="Now. Go!"),
        ])

    def test_missing_word_timestamps(self):
        seg = SimpleNamespace(start=0, end=2, text="Box this lap.", words=None)
        self.assertEqual(list(_cues(_tokens([seg]), 2)), [
            dict(start=0, end=2, text="Box this lap."),
        ])

if __name__ == "__main__":
    unittest.main()
