import json
import os
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from provider_models import catalog, discover


class ProviderModels(unittest.TestCase):
    @patch('provider_models.executable', return_value='codex.cmd')
    @patch('provider_models.subprocess.run')
    def test_codex_catalog_and_fallback(self, run, _):
        data = dict(models=[dict(slug='visible', visibility='list'), dict(slug='hidden', visibility='hide'),
                            dict(slug='visible'), dict(slug='--flag'), dict(slug='custom-2'), None])
        with tempfile.TemporaryDirectory() as folder, patch.object(os, 'environ', dict(os.environ, CODEX_HOME=folder)):
            cache = Path(folder) / 'models_cache.json'
            cache.write_text(json.dumps(dict(models=[dict(slug='cached')])), encoding='utf8')
            run.return_value = subprocess.CompletedProcess([], 0, stdout=json.dumps(data))
            self.assertEqual(catalog('codex'), (['visible', 'custom-2'], 'cli'))
            self.assertEqual(run.call_args.args[0], ['codex.cmd', 'debug', 'models'])
            run.return_value.stdout = 'invalid'
            self.assertEqual(catalog('codex'), (['cached'], 'cache'))
            cache.write_text('{}', encoding='utf8')
            self.assertEqual(catalog('codex')[0], [])


    @patch('provider_models.subprocess.run')
    def test_cursor_only_labeled_ids(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, stdout=(
            'Available models\r\n\n\x1b[32mauto\x1b[0m - Auto (default)\n'
            'composer-1.5 - Composer 1.5\n'
            'auto - Auto\nwarning - login required\n--bad - flag\nbad&cmd - unsafe\n'
            'Use --model <id> to switch models\n'))
        self.assertEqual(discover('cursor', 'agent.exe'), ['auto', 'composer-1.5'])
        self.assertEqual(run.call_args.args[0], ['agent.exe', '--list-models'])
        self.assertEqual(run.call_args.kwargs['stdin'], subprocess.DEVNULL)
        self.assertGreater(run.call_args.kwargs['timeout'], 0)

    @patch('provider_models.subprocess.run')
    def test_opencode_only_provider_model_ids(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, stdout=(
            'loading\n1/10\nopenai/gpt-5.4\nopenrouter/vendor/model:free\n'
            'openai/gpt-5.4\nhttps://example.org\nprovider/\n/invalid\n'
            'provider/bad&arg\nwarning: check your provider/model\n'))
        self.assertEqual(discover('opencode', 'opencode.cmd'), ['openai/gpt-5.4', 'openrouter/vendor/model:free'])
        self.assertEqual(run.call_args.args[0], ['opencode.cmd', 'models'])

    @patch('provider_models.subprocess.run')
    def test_unavailable_or_failed_catalog(self, run):
        self.assertEqual(discover('unknown', 'command'), [])
        self.assertEqual(discover('cursor', None), [])
        run.assert_not_called()
        run.side_effect = [subprocess.CompletedProcess([], 1, stdout='openai/gpt-5.4'),
                           FileNotFoundError(), subprocess.TimeoutExpired('opencode', 15)]
        for _ in range(3):
            self.assertEqual(discover('opencode', 'opencode.exe'), [])
