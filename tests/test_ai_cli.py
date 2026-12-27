import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import ai_cli as cli
import configured_models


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
                        self.assertEqual('dsh.exe' if os.name == 'nt' else 'dsh', args[0])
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

    def test_posix_and_windows_launchers(self):
        for host, suffix in [('posix',''),('nt','.cmd')]:
            available = {'agent'+suffix, 'dsh'+suffix, 'codex'+suffix}
            with patch.object(cli.os, 'name', host), patch.object(cli.shutil, 'which', side_effect=lambda x: x if x in available else None):
                self.assertEqual(cli.executable('cursor'), 'agent'+suffix)
                self.assertEqual(cli.executable('deepseek'), 'dsh'+suffix)
                self.assertEqual(cli.executable('codex'), 'codex'+suffix)

    def test_global_npm_model_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            models = root/'lib/node_modules/@google/gemini-cli/node_modules/@google/gemini-cli-core/dist/src/config/models.js'
            models.parent.mkdir(parents=True)
            models.write_text('export const GEMINI_MODEL_ALIAS_FAST = "fast";', encoding='utf8')
            with patch.object(configured_models,'os',name='posix'):
                self.assertEqual(list(configured_models._gemini_models(root/'bin/gemini')), ['fast'])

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
