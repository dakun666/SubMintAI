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

    def test_skill_install_and_export(self):
        shutil.copytree(Path(__file__).resolve().parents[1]/'skills', self.root/'skills')
        self.env.update(HOME=str(self.root), USERPROFILE=str(self.root))
        for options, directory in [((), '.agents/skills'), (('--agent', 'claude'), '.claude/skills'),
                                   (('--dir', 'custom 目录'), 'custom 目录')]:
            result = self.cli('skill', 'install', *options)
            skill = self.root/directory/'submint/SKILL.md'
            self.assertEqual(Path(result['path']), skill.resolve())
            self.assertEqual(result, self.cli('skill', 'install', *options))
        prefix = json.loads(skill.read_text('utf8').split('```json')[1].split('```')[0])
        output = subprocess.check_output([*prefix, 'run', self.media/'a clip.mp4', '--source-subtitles',
                                          self.source, '--format', 'srt'], cwd=self.media, env=self.env,
                                         encoding='utf8', timeout=30)
        self.assertIn('Hello', Path(json.loads(output.splitlines()[-1])['output']).read_text('utf8'))
        skill.write_text('custom', encoding='utf8')
        self.assertIn('error', self.cli('skill', 'install', *options, code=1))
        self.assertEqual(skill.read_text('utf8'), 'custom')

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
        (self.app/'fast_subtitles.py').rename(self.app/'engine.py')
        (self.app/'fast_subtitles.py').write_text(
            'from engine import add_options\nif __name__ == "__main__":\n import time\n time.sleep(25)\n', encoding='utf8')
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
