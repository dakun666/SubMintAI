import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import windows_cli_path as cli


class UserPath(unittest.TestCase):
    def setUp(self):
        self.folder = r'C:\Tools\SubMint AI'
        self.directory = MagicMock(spec=Path)
        self.directory.__str__.return_value = self.folder
        self.directory.is_absolute.return_value = True
        self.directory.is_dir.return_value = True
        reg = self.reg = MagicMock(REG_SZ=1, REG_EXPAND_SZ=2, KEY_QUERY_VALUE=1, KEY_SET_VALUE=2)
        self.env, self.backup = MagicMock(), MagicMock()
        reg.CreateKeyEx.side_effect = [self.env, self.backup]
        reg.ExpandEnvironmentStrings.side_effect = lambda s: s.replace('%TOOLS%', r'C:\Tools')
        self.send = MagicMock(return_value=1)
        patches = [patch.object(cli, 'winreg', reg), patch.object(cli.time, 'time_ns', return_value=123),
                   patch.object(cli.ctypes, 'WinDLL', create=True, return_value=MagicMock(SendMessageTimeoutW=self.send))]
        for mock in patches:
            mock.start()
            self.addCleanup(mock.stop)

    def test_backup_before_write_and_broadcast(self):
        original = r'%TOOLS%\Other;C:\旧工具;'
        updated = original + self.folder
        self.reg.QueryValueEx.side_effect = [(original, 2), (updated, 2)]
        self.assertTrue(cli.ensure_user_path(self.directory))
        self.assertEqual(self.reg.CreateKeyEx.call_args_list, [
            call(self.reg.HKEY_CURRENT_USER, 'Environment', 0, 3),
            call(self.reg.HKEY_CURRENT_USER, r'Software\SubMintAI\PathBackups', 0, 2)])
        self.assertEqual(self.reg.SetValueEx.call_args_list, [
            call(self.backup.__enter__(), 'Path-123', 0, 2, original),
            call(self.env.__enter__(), 'Path', 0, 2, updated)])
        self.send.assert_called_once_with(0xffff, 0x001a, 0, 'Environment', 2, 2000, None)

    def test_reg_sz_stays_literal(self):
        old = r'C:\First;%TOOLS%\SubMint AI'
        updated = old + ';' + self.folder
        self.reg.QueryValueEx.side_effect = [(old, 1), (updated, 1)]
        self.assertTrue(cli.ensure_user_path(self.directory))
        self.reg.ExpandEnvironmentStrings.assert_not_called()
        self.reg.SetValueEx.assert_called_with(self.env.__enter__(), 'Path', 0, 1, updated)

    def test_missing_path(self):
        self.reg.QueryValueEx.side_effect = [FileNotFoundError(), (self.folder, 2)]
        self.assertTrue(cli.ensure_user_path(self.directory))
        self.reg.SetValueEx.assert_called_once_with(self.env.__enter__(), 'Path', 0, 2, self.folder)

    def test_existing_expanded_quoted_path_is_untouched(self):
        self.reg.QueryValueEx.return_value = (r'C:\Other; "%TOOLS%/SUBMINT AI/" ;D:\End', 2)
        self.assertFalse(cli.ensure_user_path(self.directory))
        self.reg.SetValueEx.assert_not_called()
        self.send.assert_not_called()

    def test_invalid_type_and_injection(self):
        self.directory.__str__.return_value = r'C:\Bad;C:\Extra'
        with self.assertRaises(ValueError):
            cli.ensure_user_path(self.directory)
        self.reg.CreateKeyEx.assert_not_called()
        self.directory.__str__.return_value = self.folder
        self.reg.QueryValueEx.return_value = ([], 7)
        with self.assertRaises(ValueError):
            cli.ensure_user_path(self.directory)
        self.reg.SetValueEx.assert_not_called()
        self.send.assert_not_called()

    def test_failed_backup_blocks_write(self):
        self.reg.QueryValueEx.return_value = ('old', 1)
        self.reg.SetValueEx.side_effect = PermissionError()
        with self.assertRaises(PermissionError):
            cli.ensure_user_path(self.directory)
        self.reg.SetValueEx.assert_called_once_with(self.backup.__enter__(), 'Path-123', 0, 1, 'old')
        self.send.assert_not_called()

    def test_failed_verification(self):
        self.reg.QueryValueEx.return_value = ('unchanged', 1)
        with self.assertRaises(OSError):
            cli.ensure_user_path(self.directory)
        self.send.assert_not_called()

    def test_notification_timeout_keeps_successful_registration(self):
        self.reg.QueryValueEx.side_effect = [('', 1), (self.folder, 1)]
        self.send.return_value = 0
        self.assertTrue(cli.ensure_user_path(self.directory))
        self.send.assert_called_once()

    def test_notification_error_keeps_successful_registration(self):
        self.reg.QueryValueEx.side_effect = [FileNotFoundError(), (self.folder, 2)]
        self.send.side_effect = OSError()
        self.assertTrue(cli.ensure_user_path(self.directory))
        self.send.assert_called_once()
