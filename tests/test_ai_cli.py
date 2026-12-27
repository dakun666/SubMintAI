import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import ai_cli as cli


class AICommands(unittest.TestCase):
    def test_cli_arguments(self):
        tools = {'codex': 'exec', 'claude': '-p', 'gemini': '--prompt', 'cursor': '-p',
                 'opencode': 'run', 'deepseek': '--profile'}
        self.assertEqual(tools.keys(), cli.PROVIDERS.keys())
        with patch.object(cli.shutil, 'which', side_effect=lambda name: name):
            for provider, flag in tools.items():
                with self.subTest(provider=provider):
                    args = cli.command(provider, '')
                    self.assertEqual(flag, args[1])
                    self.assertNotIn('--model', args)
                    if provider == 'deepseek':
                        self.assertEqual('dsh.exe', args[0])
                        self.assertEqual('-', args[-1])
                        with self.assertRaises(ValueError):
                            cli.command(provider, 'unsupported')
                    else:
                        model = cli.MODELS[provider][0]
                        args = cli.command(provider, model)
                        self.assertEqual(model, args[args.index('--model') + 1])
            for bad in ('--force', 'a&b', 'a|b', '%VAR%', 'x y', 'x\n'):
                with self.assertRaises(ValueError):
                    cli.command('cursor', bad)
        with patch.object(cli.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'Claude Code'):
                cli.command('claude', '')

    def test_opencode_events(self):
        events = [{'type': 'step_start'}, {'type': 'reasoning', 'part': {'text': 'ignored'}},
                  {'type': 'text', 'part': {'text': '1|Hello'}}, {'type': 'step_finish'}]
        payload = '\n'.join(map(json.dumps, events))
        self.assertEqual('1|Hello', cli.response_text('opencode', payload))
        for bad in ('{}not-json', '{"type":"error"}', '{"type":"text"}', '{"type":"tool_use"}'):
            with self.assertRaises(ValueError):
                cli.response_text('opencode', payload + '\n' + bad)

    def test_temporary_tool_policies(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(cli.subprocess, 'run') as run:
            cli.prepare_workdir('gemini', folder, 'gemini')
            self.assertIn('decision = "deny"', (Path(folder)/'subtitle_policy.toml').read_text('utf8'))
            run.return_value.returncode = 0
            self.addCleanup(cli.opencode_config.cache_clear)
            for version, key in [('1.19.6', 'permission'), ('2.0.0', 'permissions')]:
                run.return_value.stdout = version
                cli.prepare_workdir('opencode', folder, 'opencode-' + version)
                config = json.loads((Path(folder)/'opencode.json').read_text('utf8'))
                self.assertIn('deny', str(config[key]))
