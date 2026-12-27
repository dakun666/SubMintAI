import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pysubs2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import fast_subtitles as f


class FastSubtitles(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.video = self.folder/'race.mp4'
        self.video.touch()
        self.source = self.video.with_suffix('.en.srt')
        self.source.write_text('1\n00:00:00,100 --> 00:00:01,500\nBox this lap.\n\n'
                               '2\n00:00:01,500 --> 00:00:03,000\nFront wing damage.\n', 'utf8')
        p = patch.object(f, 'CACHE', self.folder/'cache')
        p.start()
        self.addCleanup(p.stop)

    def execute(self, *params):
        args = f.parser().parse_args([str(self.video), '--output', str(self.folder/'out'), *params])
        log = io.StringIO()
        with redirect_stdout(log):
            f.run(args)
        return json.loads(log.getvalue().splitlines()[-1])

    def test_no_op_english_srt_and_collision(self):
        with patch.object(f, 'translate', side_effect=AssertionError), patch.object(f,'transcribe',side_effect=AssertionError):
            opts = ('--language','en','--format','srt')
            event = self.execute(*opts)
            target = Path(event['output'])
            self.assertEqual([s['name'] for s in event['steps']], ['读取原文','导出校验'])
            self.assertEqual(pysubs2.load(str(target))[0].plaintext, 'Box this lap.')
            self.assertEqual(self.execute(*opts, '--font-size','55')['stage'], '已跳过')
            target.write_text('keep')
            self.assertNotEqual(self.execute(*opts)['output'], str(target))
            self.assertEqual(target.read_text(),'keep')

    def test_translation_reuse_across_format_and_language(self):
        with patch.object(f.subprocess, 'run') as run, patch.object(f.shutil,'which',return_value='codex.exe'):
            run.return_value.returncode = 0
            run.return_value.stdout = '1|这圈进站。\n2|前翼受损。'
            ass = self.execute()
            srt = self.execute('--language','bilingual','--format','srt')
            self.assertEqual(run.call_count,1)
            self.assertEqual(pysubs2.load(ass['output'])[0].plaintext,'这圈进站。')
            self.assertEqual(pysubs2.load(srt['output'])[1].plaintext,'前翼受损。\nFront wing damage.')
            self.assertEqual(srt['steps'][1]['status'],'已复用')

    def make_model(self):
        (self.folder/'model.bin').write_bytes(b'mock')
        for name in ('config.json', 'tokenizer.json'):
            (self.folder/name).write_text('{}', encoding='utf8')

    def test_default_model_must_have_local_tokenizer_only_for_asr(self):
        with patch.object(f, 'MODEL', self.folder), patch.object(f, 'transcribe', side_effect=AssertionError):
            self.make_model()
            (self.folder/'tokenizer.json').unlink()
            self.execute('--language', 'en')
            self.video = self.folder/'missing-source.mp4'
            self.video.touch()
            with self.assertRaisesRegex(ValueError, 'tokenizer.json'):
                self.execute('--language', 'en')

    def test_asr_and_parallel_order(self):
        def stream(video, job, progress, audio_progress, source_language, model_dir, hotwords):
            audio_progress(1,1,False)
            for n in range(201):
                progress(n,201)
                yield dict(start=n, end=n+1, text=f'Lap {n}')
            progress(201,201)
        def translate(job, first, texts, before, after, scene):
            return [s.replace('Lap','圈') for s in texts],False
        with patch.object(f,'transcribe',stream), patch.object(f,'translate',translate), patch.object(f,'MODEL',self.folder):
            self.make_model()
            self.video = self.folder/'second.mp4'
            self.video.touch()
            event = self.execute()
            self.assertEqual([s.plaintext for s in pysubs2.load(event['output'])],[f'圈 {i}' for i in range(201)])
            self.assertTrue(all(s['percent']==100 for s in event['steps']))
            with patch.object(f,'transcribe',side_effect=AssertionError):
                self.assertEqual(self.execute('--format','srt')['steps'][0]['status'],'已复用')

    def test_no_remote_call_for_exact_imports(self):
        lib = self.folder / 'library.json'
        data = dict(name='无线电', phrases={'Box this lap.':'这圈进站。','Front wing damage.':'前翼受损。'})
        with patch.object(f, 'request_lines', side_effect=AssertionError):
            for text in ('这圈进站。','本圈进站。'):
                data['phrases']['Box this lap.'] = text
                lib.write_text(json.dumps(data), 'utf8')
                event = self.execute('--library', str(lib))
                self.assertEqual(pysubs2.load(event['output'])[0].plaintext, text)
                self.assertIn('整句命中 2 条', event['steps'][1]['detail'])

    def test_library_only_matches_full_phrases(self):
        lib = f.load_library(f.F1_LIBRARY)
        with patch.object(f, 'request_lines', return_value=(['我们不进站。'],False)) as remote:
            lines, _ = f.translate(self.folder, 5, ['Box, box.', 'We will not box this lap.'], [], [], lib)
            self.assertEqual(lines, ['进站，进站。','我们不进站。'])
            self.assertEqual(remote.call_args.args[2], [6])
        self.assertNotIn('F1', f.PROMPT)

    def test_suspect_translation_is_rechecked(self):
        rows = [dict(en='Signal [bleep] lost.',text='信号。')]
        with patch.object(f, 'request_lines', return_value=(['信号中断。'],False)), redirect_stdout(io.StringIO()):
            f.proofread(rows,self.folder,dict(terms={},phrases={}),f.Timeline(['自动校对']))
        self.assertEqual(rows[0]['text'],'信号中断。')

    def test_reject_missing_duplicate_and_empty(self):
        for raw in ('1|这圈', '1|一\n1|二', '1|\n2|二', '2|一\n1|二'):
            with self.assertRaises(ValueError):
                f.parse(raw,range(1,3))


if __name__ == '__main__':
    unittest.main()
