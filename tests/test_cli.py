"""Offline subprocess checks for the CLI, without Qt, model weights or accounts."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from subtitle_paths import FF, PROBE


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / 'app'
        shutil.copytree(Path(__file__).resolve().parents[1]/'app', self.app, ignore=shutil.ignore_patterns('__pycache__'))
        self.media = self.root/'media'
        self.media.mkdir()
        for name in ('a clip.mp4','字幕.mkv','old.zh-en.srt.mkv'):
            (self.media/name).touch()
        self.source = self.root/'sample.srt'
        self.source.write_text('1\n00:00:00,000 --> 00:00:01,000\nHello\n', encoding='utf8')
        self.cmd = [sys.executable, str(self.app/'submint.py')]
        self.env = dict(os.environ, PYTHONUTF8='1', SUBTITLE_MODEL='')

    def cli(self, *args, code=0):
        result = subprocess.run([*self.cmd, *args], cwd=self.root, encoding='utf8', env=self.env,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout[-800:])
        return json.loads(result.stdout.splitlines()[-1])

    def test_directory_and_original(self):
        for name in ('a clip.en.srt','字幕.orig.srt'):
            shutil.copyfile(self.source, self.media/name)
        opts = ('run','media','--output','out','--format','srt')
        result = self.cli(*opts)
        self.assertEqual(result['index'], 2)
        self.assertEqual(len(list((self.root/'out').glob('*.srt'))), 2)
        self.assertIn('Hello', Path(result['output']).read_text('utf8'))
        self.assertEqual(self.cli(*opts)['stage'], '已跳过')
        self.assertIn('error', self.cli(*opts, '--source-subtitles', 'sample.srt', code=1))

    def test_job_options_round_trip(self):
        result = self.cli('run', 'media/a clip.mp4', '--source-subtitles', 'sample.srt',
                          '--font=--format', '--margin', '0')
        output = Path(result['output']).read_text('utf8')
        self.assertIn('Style: Default,--format,', output)
        self.assertIn('Hello', output)

    def test_track_listing_and_overrides(self):
        video = self.media / 'tracks.mkv'
        subprocess.run([FF, '-v', 'error', '-f', 'lavfi', '-i', 'color=size=160x90:duration=2',
                        '-i', self.source, '-map', '0:v', '-map', '1:s', '-c:v', 'mpeg4', '-c:s', 'copy',
                        '-metadata:s:s:0', 'language=eng', '-metadata:s:s:0', 'title=English', video], check=True)
        self.env.update(PYVIDEOTRANS_HOME='', SUBMINT_MEDIA_ROOT=str(self.media.resolve()),
                        PATH=os.pathsep.join([str(FF.parent), str(PROBE.parent), os.environ['PATH']]))
        track, = self.cli('tracks', video)['tracks']
        self.assertEqual((track['index'], track['language'], track['title'], track['supported']),
                         (1, 'en', 'English', True))
        video.with_suffix('.en.srt').write_text(self.source.read_text('utf8').replace('Hello', 'Sidecar'), 'utf8')
        self.cli('queue', 'add', video, '--format', 'srt', '--subtitle-track', '1')
        result = self.cli('queue', 'run')
        self.assertIn('Hello', Path(result['output']).read_text('utf8'))
        self.cli('queue', 'source', '1', '--transcribe')
        self.cli('queue', 'run', code=1)  # No speech model, even though both subtitle sources exist.
        self.cli('queue', 'source', '1')
        result = self.cli('queue', 'resume')
        self.assertIn('Sidecar', Path(result['output']).read_text('utf8'))
        self.env['SUBMINT_MEDIA_ROOT'] = str(self.app)
        self.assertIn('outside', self.cli('tracks', video, code=1)['error'])

    def test_source_selection_validation_and_zero_index(self):
        self.assertIn('one video', self.cli('run', 'media', '--subtitle-track', '0', code=1)['error'])
        self.cli('queue', 'add', 'media/a clip.mp4', '--source-subtitles', 'sample.srt')
        for args, expected in [
                (('--subtitle-track', '0'), (None, 0, False)),
                (('sample.srt',), (str(self.source.resolve()), None, False)),
                (('--transcribe',), (None, None, True)),
                ((), (None, None, False))]:
            options = self.cli('queue', 'source', '1', *args)['jobs'][0]['options']
            self.assertEqual((options['english'], options['subtitle_track'], options['transcribe']), expected)
        for args in [('run', 'media', '--subtitle-track', '-1'),
                     ('run', 'media', '--subtitle-track', '0', '--transcribe'),
                     ('queue', 'source', '1', 'sample.srt', '--subtitle-track', '0')]:
            result = subprocess.run([*self.cmd, *args], cwd=self.root, env=self.env, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b'--subtitle-track', result.stderr)

    def test_language_selection_validation_and_queue(self):
        job, = self.cli('queue', 'add', 'media/a clip.mp4', '--languages', 'zho, eng')['jobs']
        self.assertEqual(job['options']['languages'], 'zh,en')
        self.assertIsNone(job['options']['language'])
        invalid = [('',), ('source,',), ('en,,zh',), ('source,zh,en',), ('source,source',),
                   ('en,eng',), ('chi,zh',), ('unknown',), ('zz',), ('en', '--language', 'en')]
        for args in invalid:
            with self.subTest(args=args):
                result = subprocess.run([*self.cmd, 'run', 'media', '--languages', *args], cwd=self.root,
                                        env=self.env, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2)
                self.assertIn(b'--languages', result.stderr)

    def test_translation_only_and_line_order(self):
        self.env['PATH'] = ''
        self.source.write_text('1\n00:00:00,000 --> 00:00:01,000\nBonjour\n', 'utf8')
        (self.root/'english.json').write_text(json.dumps(
            dict(name='Greeting', language='en', phrases={'Bonjour': 'Hello'})), 'utf8')
        opts = ('run', 'media/a clip.mp4', '--source-subtitles', 'sample.srt', '--source-language', 'fr',
                '--library', 'english.json', '--format', 'srt')
        for fields, suffix, expected in [('eng', 'translated-en', 'Hello'), ('source,en', 'en-fr', 'Bonjour\nHello'),
                                         ('en,source', 'en-source', 'Hello\nBonjour')]:
            with self.subTest(fields=fields):
                event = self.cli(*opts, '--languages', fields)
                output = Path(event['output'])
                self.assertEqual(output.name, f'a clip.{suffix}.srt')
                self.assertEqual(output.read_text('utf8').strip().splitlines()[2:], expected.splitlines())
        self.assertFalse((self.media/'a clip.en.srt').exists())
        self.assertEqual(self.cli(*opts, '--languages', 'en')['stage'], '已跳过')

    def test_skill_install_and_export(self):
        shutil.copytree(Path(__file__).resolve().parents[1]/'skills', self.root/'skills')
        self.env.update(HOME=str(self.root), USERPROFILE=str(self.root))
        for options, directory in [((), '.agents/skills'), (('--agent', 'claude'), '.claude/skills'),
                                   (('--dir', 'custom 目录'), 'custom 目录')]:
            result = self.cli('skill', 'install', *options)
            skill = self.root/directory/'submint/SKILL.md'
            self.assertEqual(Path(result['path']), skill.resolve())
            self.assertEqual(result, self.cli('skill', 'install', *options))
        guide = skill.read_text('utf8')
        self.assertIn('--languages zh', guide)
        self.assertIn('--languages zh,en', guide)
        self.assertIn('submint tracks VIDEO', guide)
        self.assertIn('--subtitle-track INDEX', guide)
        self.assertIn('--transcribe', guide)
        prefix = json.loads(guide.split('```json')[1].split('```')[0])
        output = subprocess.check_output([*prefix, 'run', self.media/'a clip.mp4', '--source-subtitles',
                                          self.source, '--format', 'srt'], cwd=self.media, env=self.env,
                                         encoding='utf8', timeout=30)
        self.assertIn('Hello', Path(json.loads(output.splitlines()[-1])['output']).read_text('utf8'))
        skill.write_text('custom', encoding='utf8')
        self.assertIn('error', self.cli('skill', 'install', *options, code=1))
        self.assertEqual(skill.read_text('utf8'), 'custom')

    def test_media_root_rejects_explicit_outside_source(self):
        self.env['SUBMINT_MEDIA_ROOT'] = str(self.media)
        result = self.cli('run', 'media/a clip.mp4', '--source-subtitles', self.source,
                          '--languages', 'zh', code=1)
        self.assertIn('outside', result['message'])

    def test_media_root_checks_implicit_sidecar(self):
        self.env['SUBMINT_MEDIA_ROOT'] = str(self.media)
        try:
            (self.media/'a clip.en.srt').symlink_to(self.source)
        except OSError:
            self.skipTest('Cannot create a symlink')
        result = self.cli('run', 'media/a clip.mp4', code=1)
        self.assertIn('outside', result['message'])

    def test_combined_install_and_rollback(self):
        shutil.copytree(Path(__file__).resolve().parents[1]/'skills', self.root/'skills')
        home = self.root/'home with spaces'
        self.env.update(HOME=str(home), USERPROFILE=str(home), PATH=str(self.root))
        # Substitute the platform helper inside this disposable copy. Never edit the host PATH.
        if os.name == 'nt':
            python = self.root/'.submint/Scripts/python.exe'
            python.parent.mkdir(parents=True)
            python.touch()
        module = 'windows_cli_path' if os.name == 'nt' else 'unix_cli_path'
        (self.app/(module+'.py')).write_text(
            "def ensure_user_path(directory):\n"
            "    if not (directory/'ok').exists(): raise OSError('simulated failure')\n"
            "    return True\n", encoding='utf8')
        args = ('skill', 'install', '--with-cli', '--agent', 'claude')
        launcher = (self.root/'.submint/commands/submint.cmd' if os.name == 'nt'
                    else home/'.local/bin/submint')
        skill = home/'.claude/skills/submint/SKILL.md'
        self.assertIn('simulated failure', self.cli(*args, code=1)['error'])
        self.assertFalse(launcher.exists())
        self.assertFalse(skill.exists())
        (launcher.parent/'ok').touch()
        result = self.cli(*args)
        self.assertTrue(launcher.samefile(result['cli']))
        self.assertEqual(Path(result['path']), skill.resolve())
        self.assertEqual(result, self.cli(*args))
        launcher.write_text('custom command', encoding='utf8')
        self.assertIn('error', self.cli('skill', 'install', '--with-cli', code=1))
        self.assertFalse((home/'.agents/skills/submint/SKILL.md').exists())
        self.assertEqual(launcher.read_text('utf8'), 'custom command')
        launcher.unlink()
        self.cli(*args)
        if os.name != 'nt':
            version = subprocess.check_output([launcher, '--version'], cwd=self.media, env=self.env)
            self.assertTrue(version.startswith(b'submint '))

    def test_queue_edit_failure_and_restart(self):
        self.cli('queue','add','media','--font-size','36','--margin','20','--position','top-left')
        self.assertEqual(len(self.cli('queue','add','media')['jobs']), 2)
        self.cli('queue','move','2','1')
        job = self.cli('queue','source','1','sample.srt')['jobs'][0]
        self.assertTrue(job['video'].endswith('字幕.mkv'))
        self.cli('queue','run',code=1)
        jobs = self.cli('queue','list')['jobs']
        self.assertEqual([j['status'] for j in jobs], ['done','failed'])
        self.assertIn('Hello', Path(jobs[0]['progress']['output']).read_text('utf8'))
        self.cli('queue','source','2','sample.srt')
        self.assertEqual(self.cli('queue','resume')['index'], 2)
        self.assertEqual(len(self.cli('queue','remove','1')['jobs']), 1)
        self.assertEqual(self.cli('queue','clear')['jobs'], [])
        self.assertTrue(self.source.exists())
        self.assertIn('error', self.cli('queue','--name','../other','list',code=1))

    def test_pause_while_worker_silent(self):
        (self.app/'fast_subtitles.py').write_text(
            'if __name__ != "__main__": raise AssertionError("Queue commands imported the worker")\n'
            'import time\ntime.sleep(25)\n', encoding='utf8')
        self.cli('queue','add','media')
        with subprocess.Popen([*self.cmd,'queue','run'], cwd=self.root, env=self.env) as runner:
            try:
                for _ in range(40):
                    if self.cli('queue','list')['jobs'][0]['status'] == 'running':
                        break
                    time.sleep(.1)
                self.cli('queue','clear',code=1)
                self.cli('queue','pause')
                self.assertEqual(runner.wait(timeout=8),130)
                self.assertEqual(self.cli('queue','list')['jobs'][0]['status'], 'paused')
            finally:
                if runner.poll() is None:
                    runner.kill()

    def test_multilingual_registry(self):
        for code, text in [('fr', 'Bonjour'), ('de', 'Hallo')]:
            config = dict(name='Station', language=code, phrases={'Hello': text})
            path = self.root/(code + '.json')
            path.write_text(json.dumps(config), encoding='utf8')
            self.assertEqual(self.cli('glossaries','import',path)['name'], 'Station@'+code)
        result = self.cli('run','media/a clip.mp4','--source-subtitles','sample.srt','--source-language','en',
                          '--glossary','Station@fr','--language','bilingual-fr','--format','srt')
        self.assertIn('Hello\nBonjour', Path(result['output']).read_text('utf8'))

    def test_registry(self):
        (self.root/'station.json').write_text('{"name":"Station","phrases":{"Hello":"你好"}}',encoding='utf8')
        self.cli('glossaries','import','station.json')
        self.assertIn('Station', self.cli('glossaries','list')['registered'])
        event = self.cli('run','media/a clip.mp4','--source-subtitles','sample.srt','--glossary','Station',
                         '--language','bilingual','--format','srt')
        self.assertIn('Hello\n你好', Path(event['output']).read_text('utf8'))
        folder = self.root/'test-model'
        folder.mkdir()
        for name in ('model.bin','config.json','tokenizer.json'):
            (folder/name).write_text('{}',encoding='utf8')
        self.cli('models','import',folder)
        self.assertEqual(self.cli('models','list')['registered']['test-model'],str(folder.resolve()))
