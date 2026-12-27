import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import unix_cli_path as cli


class UnixPathTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'test home'
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        home = patch.object(Path, 'home', return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        env = patch.object(os, 'environ', {'PATH': str(self.bin)})
        env.start()
        self.addCleanup(env.stop)

    def test_mac_launcher_path_does_not_mask_missing_terminal_config(self):
        with patch.object(sys, 'platform', 'darwin'):
            self.assertTrue(cli.ensure_user_path(self.bin))
            self.assertFalse(cli.ensure_user_path(self.bin))
        self.assertIn(b'$HOME/.local/bin', (self.home / '.zshrc').read_bytes())
        self.assertFalse((self.home / '.bashrc').exists())

    def test_bash_preserves_original_and_respects_login_precedence(self):
        os.environ['SHELL'] = '/bin/bash'
        rc = self.home / '.bashrc'
        original = b'# export PATH="$HOME/.local/bin:$PATH"\n# custom \xff'
        rc.write_bytes(original)
        login = self.home / '.bash_profile'
        login.write_bytes(b'if [ -f ~/.bashrc ]; then . "$HOME/.bashrc"; fi\n')
        self.assertTrue(cli.ensure_user_path(self.bin))
        self.assertFalse(cli.ensure_user_path(self.bin))
        self.assertTrue(rc.read_bytes().startswith(original + b'\n'))
        self.assertEqual([p.read_bytes() for p in self.home.glob('*.bak')], [original])
        self.assertFalse((self.home / '.profile').exists())
        self.assertNotIn(b'SubMintAI', login.read_bytes())

    def test_bash_existing_interactive_and_new_login(self):
        os.environ['SHELL'] = '/bin/bash'
        (self.home / '.bashrc').write_bytes(b'export PATH="$HOME/.local/bin:$PATH"\n')
        self.assertTrue(cli.ensure_user_path(self.bin))
        self.assertFalse(cli.ensure_user_path(self.bin))
        self.assertIn(b'SubMintAI', (self.home / '.profile').read_bytes())
        self.assertEqual(list(self.home.glob('*.bak')), [])

    def test_custom_shell_config_directories(self):
        folder = self.home / 'config'
        os.environ.update(SHELL='/usr/bin/fish', XDG_CONFIG_HOME=str(folder))
        self.assertTrue(cli.ensure_user_path(self.bin))
        self.assertFalse(cli.ensure_user_path(self.bin))
        self.assertIn(b'status is-interactive', (folder / 'fish/config.fish').read_bytes())
        os.environ.update(SHELL='/bin/zsh', ZDOTDIR=str(folder))
        (folder / '.zshrc').write_bytes(b'path=(~/.local/bin $path)\n')
        self.assertFalse(cli.ensure_user_path(self.bin))
        self.assertFalse((self.home / '.zshrc').exists())

    def test_bash_checks_login_file_before_touching_rc(self):
        os.environ['SHELL'] = '/bin/bash'
        rc = self.home / '.bashrc'
        rc.write_bytes(b'# keep')
        login = self.home / '.profile'
        login.write_bytes(b'# read only')
        with patch.object(os, 'access', side_effect=lambda path, mode: path != login):
            with self.assertRaises(PermissionError):
                cli.ensure_user_path(self.bin)
        self.assertEqual(rc.read_bytes(), b'# keep')
        self.assertFalse(list(self.home.glob('*.bak')))

    def test_relative_config_roots_are_rejected(self):
        for shell, key in [('zsh', 'ZDOTDIR'), ('fish', 'XDG_CONFIG_HOME')]:
            os.environ.update(SHELL=shell, **{key: 'relative'})
            with self.assertRaises(ValueError):
                cli.ensure_user_path(self.bin)
