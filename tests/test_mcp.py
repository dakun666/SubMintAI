"""Drive the actual stdio server without an Agent account."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


class Agent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        shutil.copytree(Path(__file__).resolve().parents[1]/'app', self.base/'app',
                        ignore=shutil.ignore_patterns('__pycache__'))
        self.media = self.base/'media'
        self.media.mkdir()
        (self.media/'clip.mp4').touch()
        (self.media/'字幕.srt').write_text('1\n00:00:00,100 --> 00:00:01,200\nHello\n', encoding='utf8')
        self.server = subprocess.Popen([sys.executable, 'app/submint.py', 'mcp', '--root', 'media'],
                                       cwd=self.base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf8')
        self.addCleanup(self.close)
        self.seq = 0
        self.assertEqual(self.rpc('initialize', protocolVersion='2025-06-18')['protocolVersion'], '2025-06-18')
        self.server.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')

    def close(self):
        self.server.stdin.close()
        self.server.stdout.close()
        self.assertEqual(self.server.wait(timeout=10), 0)

    def rpc(self, method, **params):
        self.seq += 1
        self.server.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.seq, method=method, params=params))+'\n')
        self.server.stdin.flush()
        reply = json.loads(self.server.stdout.readline())
        self.assertEqual(reply['id'], self.seq)
        return reply['result']

    def call(self, name, fail=False, **arguments):
        result = self.rpc('tools/call', name=name, arguments=arguments)
        self.assertEqual(result['isError'], fail, result)
        if not fail:
            return json.loads(result['content'][0]['text'])

    def wait(self):
        for _ in range(100):
            result = self.call('status')
            if result['status'] not in ('pending', 'running'):
                return result
            time.sleep(.1)
        self.fail('No terminal state')

    def test_tools_and_export(self):
        self.assertEqual({x['name'] for x in self.rpc('tools/list')['tools']}, {'generate','status','pause','resume'})
        for option in (dict(output='..'), dict(source_subtitles='../file.srt'), dict(language='bilingual'),
                       dict(ai_cli='codex'), dict(format=1)):
            self.call('generate', True, video='clip.mp4', **option)
        self.call('generate', True, video='../outside.mp4')
        self.assertEqual(self.call('status')['status'], 'idle')
        self.call('generate', video='clip.mp4', source_subtitles='字幕.srt', output='out', format='srt')
        result = self.wait()
        self.assertEqual(result['status'], 'done', result)
        self.assertIn('Hello', Path(result['progress']['output']).read_text('utf8'))

    def test_host_glossary_extends_translation_choices(self):
        config = self.base/'fr.json'
        config.write_text('{"name":"FR","language":"fr"}', encoding='utf8')
        query = dict(jsonrpc='2.0', id=1, method='tools/list')
        response = subprocess.check_output(
            [sys.executable, 'app/submint.py', 'mcp', '--root', 'media', '--allow-translation', '--library', config],
            cwd=self.base, input=json.dumps(query)+'\n', encoding='utf8', timeout=10)
        tool = json.loads(response)['result']['tools'][0]
        self.assertIn('bilingual-fr', tool['inputSchema']['properties']['language']['enum'])

    def test_pause_resume(self):
        worker = self.base/'app/fast_subtitles.py'
        engine = worker.read_bytes()
        worker.write_text('import time\ntime.sleep(20)\n', encoding='utf8')
        self.call('generate', video='clip.mp4', source_subtitles='字幕.srt')
        time.sleep(.3)
        self.call('pause')
        self.assertEqual(self.wait()['status'], 'paused')
        worker.write_bytes(engine)
        self.call('resume')
        self.assertEqual(self.wait()['status'], 'done')

    def test_implicit_sidecar_outside_media(self):
        outside = self.base/'private.srt'
        shutil.copyfile(self.media/'字幕.srt', outside)
        try:
            (self.media/'clip.en.srt').symlink_to(outside)
        except OSError:
            self.skipTest('Cannot create a symlink')
        self.call('generate', video='clip.mp4')
        result = self.wait()
        self.assertEqual(result['status'], 'failed')
        self.assertIn('outside', result['progress']['message'])
