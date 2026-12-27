import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import configured_models as models


class ConfiguredModels(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        patch.object(Path, 'home', return_value=self.home).start()
        patch.dict(os.environ, {}, clear=True).start()
        self.run = patch.object(models.subprocess, 'run').start()
        self.addCleanup(patch.stopall)

    def test_claude_only_sends_sdk_initialize(self):
        def initialize(cmd, **kwargs):
            self.assertEqual(cmd[cmd.index('--input-format') + 1], 'stream-json')
            self.assertEqual(kwargs['env']['CLAUDE_CODE_SAFE_MODE'], '1')
            request = json.loads(kwargs['input'])
            self.assertEqual(request['type'], 'control_request')
            self.assertEqual(request['request'], {'subtype': 'initialize'})
            response = {'type': 'control_response', 'response': {
                'request_id': request['request_id'], 'subtype': 'success',
                'response': {'models': [{'value': v} for v in ('sonnet', 'sonnet', None, 'x&y', 'opus[1m]')]}}}
            wrong = json.dumps({'type': 'control_response', 'response': dict(response['response'],
                                request_id='other', response={'models': [{'value': 'ignore'}]})})
            return subprocess.CompletedProcess(cmd, 0, 'notice\n' + wrong + '\n' + json.dumps(response))

        self.run.side_effect = initialize
        self.assertEqual(models.discover_with_source('claude', 'claude.exe'), (['sonnet', 'opus[1m]'], 'cli'))
        self.run.assert_called_once()

    def test_claude_fallback_respects_local_allowlist(self):
        os.environ['CLAUDE_CONFIG_DIR'] = str(self.home)
        path = self.home / 'settings.json'
        path.write_text(json.dumps({'availableModels': ['alpha', 'alpha', 'x y', None], 'model': 'other'}))
        self.run.side_effect = subprocess.TimeoutExpired('claude', 15)
        self.assertEqual(models.discover_with_source('claude', 'claude.exe'), (['alpha'], 'local'))
        path.write_text('{"model":"other","availableModels":[]}')
        self.assertEqual(models.discover_with_source('claude', None), ([], 'local'))
        path.write_text('{"model":"alpha","env":{"ANTHROPIC_DEFAULT_OPUS_MODEL":"beta","UNRELATED":"ignore"}}')
        self.assertEqual(models.discover_with_source('claude', None), (['alpha', 'beta'], 'local'))

    def test_gemini_uses_declared_models_without_running_cli(self):
        exe = self.home / 'gemini.cmd'
        (self.home / '.gemini').mkdir()
        (self.home / '.gemini/settings.json').write_text('{"model":{"name":"selected"}}')
        os.environ['GEMINI_MODEL'] = 'env-model'
        path = self.home / 'node_modules/@google/gemini-cli/node_modules/@google/gemini-cli-core/dist/src/config/models.js'
        path.parent.mkdir(parents=True)
        path.write_text("""export const GEMINI_MODEL_ALIAS_FAST = 'fast';
export const CHAT = "chat-model";
export const BAD = 'bad&model';
export const EMBEDDING = 'embedding';
export const VALID_GEMINI_MODELS = new Set([
    CHAT, BAD, CHAT, UNKNOWN,
]);
""")
        self.assertEqual(models.discover_with_source('gemini', exe),
                         (['env-model', 'selected', 'fast', 'chat-model'], 'local'))
        self.run.assert_not_called()

    def test_bad_settings_and_missing_install(self):
        (self.home / '.gemini').mkdir()
        (self.home / '.gemini/settings.json').write_text('invalid')
        self.assertEqual(models.discover_with_source('gemini', self.home / 'gemini.exe'), ([], 'local'))
        self.run.assert_not_called()
