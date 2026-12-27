import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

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
        with patch.object(f.subprocess, 'run') as run, patch.object(f,'command',return_value=['codex']) as command:
            run.return_value.returncode = 0
            run.return_value.stdout = '1|这圈进站。\n2|前翼受损。'
            ass = self.execute('--language','zh')
            srt = self.execute('--language','bilingual','--format','srt')
            self.assertEqual(run.call_count,1)
            command.assert_called_once_with('codex','')
            self.assertEqual(pysubs2.load(ass['output'])[0].plaintext,'这圈进站。')
            self.assertEqual(pysubs2.load(srt['output'])[1].plaintext,'Front wing damage.\n前翼受损。')
            self.assertEqual(srt['steps'][1]['status'],'已复用')

    def test_posix_concurrent_export_does_not_replace_winner(self):
        link = os.link
        def publish_race(tmp, out):
            if out.name == 'race.en.srt':
                out.write_text('winner', 'utf8')
            link(tmp, out)
        with patch.object(sys,'platform','linux'), patch.object(os,'link',side_effect=publish_race):
            event = self.execute('--format','srt')
        self.assertEqual(Path(event['output']).name,'race.1.en.srt')
        self.assertEqual((self.folder/'out/race.en.srt').read_text('utf8'),'winner')

    def test_job_lock_requires_release(self):
        path = self.folder/'run.lock'
        lock = f.acquire_lock(path)
        try:
            with self.assertRaisesRegex(RuntimeError, '任务仍在运行'):
                f.acquire_lock(path)
        finally:
            f.release_lock(lock)
        f.release_lock(f.acquire_lock(path))
        self.assertEqual(path.read_bytes(), b'0')

    def test_lock_refuses_to_truncate_another_file(self):
        path = self.folder/'run.lock'
        self.video.write_bytes(b'0')
        os.link(self.video, path)
        with self.assertRaises(OSError):
            f.acquire_lock(path)
        self.assertEqual(self.video.read_bytes(), b'0')

    def test_ai_provider_and_model_isolate_translation_proofreading_and_output(self):
        self.source.write_text('1\n00:00:00,100 --> 00:00:01,500\nSignal [bleep] lost.\n','utf8')
        with patch.object(f, 'command', side_effect=lambda *ai: list(ai)) as command, patch.object(f.subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '1|信号中断。'
            for provider, model in [('codex',''), ('claude',''), ('claude','test-a'), ('claude','test-b'), ('gemini','test-b')]:
                opts = ('--language','bilingual','--ai-cli',provider,'--ai-model',model)
                self.assertEqual(self.execute(*opts)['stage'], '完成')
                self.assertEqual(self.execute(*opts)['stage'], '已跳过')
                self.assertEqual(self.execute(*opts,'--format','srt')['steps'][1]['status'], '已复用')
                self.assertEqual(command.call_args_list, [call(provider,model)] * 2)
                self.assertEqual([c.args[0] for c in run.call_args_list], [[provider,model]] * 2)
                self.assertIn('现在只做校对', run.call_args.kwargs['input'])
                command.reset_mock()
                run.reset_mock()

    def test_no_cli_for_original_or_same_language(self):
        with patch.object(f,'command',side_effect=AssertionError):
            for mode in ('en','bilingual-en'):
                self.execute('--language',mode)
                self.assertEqual(self.execute('--language',mode,'--ai-cli','claude','--ai-model','test')['stage'], '已跳过')

    def test_ai_failure_reports_selected_provider_after_retry(self):
        with patch.object(f, 'command', return_value=['gemini']), patch.object(f.time, 'sleep'), patch.object(f.subprocess, 'run') as run:
            run.return_value.returncode = 7
            with self.assertRaisesRegex(RuntimeError, f.PROVIDERS['gemini'] + ' 退出码 7'):
                self.execute('--language','bilingual','--ai-cli','gemini')
            self.assertEqual(run.call_count,2)
            run.side_effect = f.subprocess.TimeoutExpired(['gemini'],200)
            with self.assertRaisesRegex(RuntimeError, f.PROVIDERS['gemini'] + ' 请求超时'):
                self.execute('--language','bilingual','--ai-cli','gemini')
            self.assertEqual(run.call_count,4)

    def test_reject_invalid_ai_options(self):
        with redirect_stderr(io.StringIO()):
            for flag, value in [('--ai-cli','unknown'), ('--ai-model','a&b')]:
                with self.assertRaises(SystemExit):
                    f.parser().parse_args(['video','--output','out',flag,value])

    def make_model(self):
        (self.folder/'model.bin').write_bytes(b'mock')
        for name in ('config.json', 'tokenizer.json'):
            (self.folder/name).write_text('{}', encoding='utf8')

    def test_missing_model_only_blocks_asr(self):
        with patch.object(f, 'MODEL', None), patch.object(f, 'transcribe', side_effect=AssertionError):
            self.execute('--language', 'en')
            self.video = self.folder/'missing-source.mp4'
            self.video.touch()
            with self.assertRaisesRegex(ValueError, '下载或导入识别模型'):
                self.execute('--language', 'en')

    def test_configured_model_must_have_local_tokenizer_only_for_asr(self):
        with patch.object(f, 'MODEL', self.folder), patch.object(f, 'transcribe', side_effect=AssertionError):
            self.make_model()
            (self.folder/'tokenizer.json').unlink()
            self.execute('--language', 'en')
            self.video = self.folder/'missing-source.mp4'
            self.video.touch()
            with self.assertRaisesRegex(ValueError, 'tokenizer.json'):
                self.execute('--language', 'en')

    @patch.object(f, 'check', lambda _: '')
    def test_asr_and_parallel_order(self):
        def stream(video, job, progress, audio_progress, source_language, model_dir, hotwords):
            audio_progress(1,1,False)
            for n in range(201):
                progress(n,201)
                yield dict(start=n, end=n+1, text=f'Lap {n}')
            progress(201,201)
        def translate(job, first, texts, before, after, scene, target, ai):
            return [s.replace('Lap','圈') for s in texts],False
        with patch.object(f,'transcribe',stream), patch.object(f,'translate',translate), patch.object(f,'MODEL',self.folder):
            self.make_model()
            self.video = self.folder/'second.mp4'
            self.video.touch()
            event = self.execute('--language','zh')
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
                event = self.execute('--library', str(lib),'--language','zh')
                self.assertEqual(pysubs2.load(event['output'])[0].plaintext, text)
                self.assertIn('整句命中 2 条', event['steps'][1]['detail'])

    def test_library_only_matches_full_phrases(self):
        lib = dict(terms={}, phrases={'Hello.':'你好。'})
        with patch.object(f, 'request_lines', return_value=(['她打了招呼。'],False)) as remote:
            lines, _ = f.translate(self.folder, 5, ['Hello.', 'She said Hello.'], [], [], lib)
            self.assertEqual(lines, ['你好。','她打了招呼。'])
            self.assertEqual(remote.call_args.args[2], [6])

    def test_library_validates_background_and_literal_prefixes(self):
        path = self.folder/'workshop.json'
        data = dict(name='Workshop', domain='metalwork', context='x'*999+'|', review_prefixes=['Cut', 'A|B'])
        path.write_text(json.dumps(data), 'utf8')
        self.assertEqual(f.load_library(path)['context'], data['context'])
        for field, value in [('context','x'*1001), ('context','a\nb'), ('context',False),
                             ('domain','x'*41), ('domain',{}), ('review_prefixes','Cut'),
                             ('review_prefixes',['']), ('review_prefixes',['a\nb']),
                             ('review_prefixes',['x'*61]), ('review_prefixes',['x']*33)]:
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError,field):
                path.write_text(json.dumps({**data, field:value}), 'utf8')
                f.load_library(path)

    def test_library_background_and_prefix_review_for_both_targets(self):
        context = 'Quoted "text" and a backslash \\'
        lib = dict(terms={}, phrases={}, context=context, review_prefixes=['Cut', 'A+B'])
        for target in ('zh','en'):
            rows = [dict(source=text, zh=f'译文{i}', en=f'Text {i}') for i,text in enumerate(
                ['CUT!', 'Cutting', 'cut_now', 'AAB', 'a+b test', 'Cut'])]
            with patch.object(f, 'request_lines', return_value=(['a','b','c'],False)) as remote, redirect_stdout(io.StringIO()):
                f.proofread(rows,self.folder,lib,f.Timeline(['自动校对']),target)
                self.assertEqual(remote.call_args.args[2], [1,5,6])
                background = json.dumps({'context': context},ensure_ascii=False)
                self.assertIn(background, remote.call_args.args[1])
                self.assertIn(background, f.translation_prompt(lib, ['Cut'], target))

    def test_domain_is_metadata_and_general_prompt_unchanged(self):
        lib = dict(domain='workshop', terms={}, phrases={})
        self.assertEqual(f.translation_prompt(lib, ['Cut'], 'zh'), f.PROMPT)
        self.assertEqual(f.translation_prompt(lib, ['Cut'], 'en'), f.EN_PROMPT)
        with patch.object(f, 'request_lines', side_effect=AssertionError), redirect_stdout(io.StringIO()):
            f.proofread([dict(source='Stop!',zh='停！')],self.folder,lib,f.Timeline(['自动校对']),'zh')
            self.execute('--scene','general')

    def test_library_review_changes_reuse_translation_but_context_changes_do_not(self):
        path = self.folder/'workshop.json'
        opts = ('--library',str(path),'--source-language','ja','--source-subtitles',str(self.source),
                '--language','bilingual-en')
        data = dict(name='Workshop', context='Risk assessment')
        with patch.object(f, 'command', return_value=['codex']), patch.object(f.subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = '1|First.\n2|Second.'
            path.write_text(json.dumps(data), 'utf8')
            self.execute(*opts)
            self.assertEqual(self.execute(*opts)['stage'], '已跳过')
            data['review_prefixes'] = ['Box']
            path.write_text(json.dumps(data), 'utf8')
            run.return_value.stdout = '1|Updated.'
            event = self.execute(*opts)
            self.assertEqual(event['steps'][1]['status'], '已复用')
            self.assertEqual(pysubs2.load(event['output'])[0].plaintext, 'Box this lap.\nUpdated.')
            data['context'] = 'Changed'
            path.write_text(json.dumps(data), 'utf8')
            run.side_effect = [f.subprocess.CompletedProcess([],0,stdout=text)
                               for text in ('1|Another.\n2|Second.', '1|Updated.')]
            self.execute(*opts)
            self.assertEqual(run.call_count,4)

    def test_suspect_translation_is_rechecked(self):
        rows = [dict(source='Signal [bleep] lost.',zh='信号。')]
        with patch.object(f, 'request_lines', return_value=(['信号中断。'],False)), redirect_stdout(io.StringIO()):
            f.proofread(rows,self.folder,dict(terms={},phrases={}),f.Timeline(['自动校对']), 'zh')
        self.assertEqual(rows[0]['zh'],'信号中断。')

    def test_same_language_and_default_skip_translation(self):
        with patch.object(f, 'request_lines', side_effect=AssertionError):
            for opts in [(), ('--language','bilingual-en'), ('--language','bilingual-en','--source-language','en')]:
                event = self.execute(*opts)
                self.assertEqual(pysubs2.load(event['output'])[0].plaintext, 'Box this lap.')
                self.assertEqual([step['name'] for step in event['steps']], ['读取原文','导出校验'])
            self.source.write_text('1\n00:00:00,100 --> 00:00:01,500\n进站。\n','utf8')
            opts = ('--source-subtitles',str(self.source),'--source-language','zh')
            event = self.execute(*opts,'--language','bilingual')
            self.assertEqual(pysubs2.load(event['output'])[0].plaintext, '进站。')
            self.assertIn('仅导出原文',event['message'])
        with patch.object(f, 'request_lines', return_value=(['Pit now.'],False)) as remote:
            event = self.execute(*opts,'--language','bilingual-en')
            self.assertEqual(remote.call_count, 1)
            self.assertEqual(remote.call_args.args[3], 'en')
            self.assertEqual(pysubs2.load(event['output'])[0].plaintext, '进站。\nPit now.')

    @patch.object(f, 'check', lambda _: '')
    def test_detected_language_skips_translation_on_first_run_and_resume(self):
        self.make_model()
        self.video = self.folder/'second.mp4'
        self.video.touch()
        def stream(video, job, progress, audio_progress, **kwargs):
            audio_progress(1,1,False)
            data = json.dumps(['en', []])
            f.atomic_json(job/'part-0.json', dict(data=data, sha256=f.digest(data.encode())))
            yield dict(start=0,end=1,text='Hello.',language='en')
        with patch.object(f,'transcribe',stream), patch.object(f,'MODEL',self.folder), patch.object(f,'translate',side_effect=AssertionError):
            opts = ('--language','bilingual-en')
            first = self.execute(*opts)
            self.assertEqual([step['name'] for step in first['steps']], ['提取音频','语音识别','导出校验'])
            self.assertEqual(self.execute(*opts)['stage'], '已跳过')
            resumed = self.execute(*opts,'--format','srt')
            self.assertEqual(resumed['steps'][0]['status'],'已复用')
            self.assertEqual(pysubs2.load(resumed['output'])[0].plaintext,'Hello.')

    def test_bilingual_targets_have_separate_translation_caches(self):
        self.source.write_text('1\n00:00:00,100 --> 00:00:01,500\nこんにちは。\n','utf8')
        opts = ('--source-language','ja','--source-subtitles',str(self.source))
        lib = self.folder/'library.json'
        lib.write_text(json.dumps(dict(name='示例', phrases={'こんにちは。':'你好。'})), 'utf8')
        def reply(*args, **kwargs):
            output = 'Hello and welcome.' if kwargs['input'].startswith(f.EN_PROMPT) else '大家好。'
            return f.subprocess.CompletedProcess([], 0, stdout='1|' + output)
        with patch.object(f.subprocess,'run',side_effect=reply) as run, patch.object(f,'command',return_value=['codex']):
            zh = self.execute(*opts,'--language','bilingual','--format','srt')
            self.assertTrue(zh['output'].endswith('.zh-ja.srt'))
            self.assertEqual(pysubs2.load(zh['output'])[0].plaintext,'こんにちは。\n大家好。')
            en = self.execute(*opts,'--language','bilingual-en','--library',str(lib))
            self.assertTrue(en['output'].endswith('.en-ja.ass'))
            self.assertEqual(pysubs2.load(en['output'])[0].plaintext,'こんにちは。\nHello and welcome.')
            reused = self.execute(*opts,'--language','bilingual-en','--format','srt')
            self.assertEqual(run.call_count, 2)
            self.assertEqual(reused['steps'][1]['status'], '已复用')
            with self.assertRaisesRegex(ValueError, '第二行字号'):
                self.execute(*opts,'--language','bilingual-en','--en-font-size','50')

    def test_language_extension_isolates_terms_phrases_and_cache(self):
        path = self.folder/'station.json'
        data = dict(name='Station', language='fra', phrases={'Box this lap.':'Arrêt ce tour.'},
                    terms={'wing':'aileron'})
        path.write_text(json.dumps(data), 'utf8')
        opts = ('--library', str(path), '--language', 'bilingual-fr', '--format', 'srt')
        with patch.object(f, 'request_lines', return_value=(['Aileron cassé.'], False)) as remote:
            result = self.execute(*opts)
            self.assertTrue(result['output'].endswith('.fr-en.srt'))
            self.assertEqual(remote.call_args.args[2:4], ([2], 'fr'))
            self.assertIn('French', remote.call_args.args[1])
            self.assertIn('aileron', remote.call_args.args[1])
            self.assertEqual(self.execute(*opts)['stage'], '已跳过')
            data['phrases']['Box this lap.'] = 'Aux stands.'
            path.write_text(json.dumps(data), 'utf8')
            result = self.execute(*opts)
            self.assertEqual(pysubs2.load(result['output'])[0].plaintext, 'Box this lap.\nAux stands.')
            remote.return_value = (['Box.', 'Flügel.'], False)
            self.execute(*opts, '--language', 'bilingual-de')
            self.assertNotIn('aileron', remote.call_args.args[1])
            self.assertEqual(remote.call_args.args[2:4], ([1, 2], 'de'))
            remote.reset_mock()
            self.execute(*opts, '--language', 'bilingual-eng')
            remote.assert_not_called()

    def test_language_only_and_english_glossaries(self):
        path = self.folder/'extension.json'
        path.write_text('{"name":"Spanish","language":"es"}', 'utf8')
        self.assertEqual(f.load_library(path)['language'], 'es')
        for value in ('../', 'zh\n', None, 42, [], 'auto', 'end'):
            path.write_text(json.dumps(dict(name='x', language=value)), 'utf8')
            with self.assertRaisesRegex(ValueError, 'language'):
                f.load_library(path)
        lib = dict(language='en', terms={}, phrases={'Avion':'Plane'})
        with patch.object(f, 'request_lines', side_effect=AssertionError):
            self.assertEqual(f.translate(self.folder, 1, ['Avion'], [], [], lib, 'en'), (['Plane'], True))

    def test_reject_missing_duplicate_and_empty(self):
        for raw in ('1|这圈', '1|一\n1|二', '1|\n2|二', '2|一\n1|二'):
            for target in ('zh','en'):
                with self.assertRaises(ValueError):
                    f.parse(raw,range(1,3),target)
        with self.assertRaisesRegex(ValueError, '没有英文译文'):
            f.parse('1|这圈进站。',[1],'en')


if __name__ == '__main__':
    unittest.main()
