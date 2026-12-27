import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import dependency_check as deps


class DependencyChecks(unittest.TestCase):
    @patch.object(deps.subprocess, 'run')
    def test_version(self, run):
        for name in ('ffmpeg', 'ffprobe'):
            run.return_value = subprocess.CompletedProcess([], 0, (name + ' version 7.1\n').encode())
            self.assertEqual(deps.check(name), '')
            self.assertEqual(run.call_args.args[0][-1], '-version')
            self.assertGreater(run.call_args.kwargs['timeout'], 0)
        self.assertEqual(deps.check('ffmpeg'), 'broken')
        run.return_value = subprocess.CompletedProcess([], 1, b'ffmpeg version 7')
        self.assertEqual(deps.check('ffmpeg'), 'broken')
        run.side_effect = [FileNotFoundError(), subprocess.TimeoutExpired('ffmpeg', 4), PermissionError()]
        self.assertEqual(deps.check('ffmpeg'), 'missing')
        self.assertEqual(deps.check('ffmpeg'), 'broken')
        self.assertEqual(deps.check('ffprobe'), 'broken')

    @patch.object(deps.subprocess, 'run')
    def test_ai_commands_never_run(self, run):
        for name in deps.PROVIDERS:
            with patch.object(deps, 'executable', side_effect=['tool.cmd', None]) as find:
                self.assertEqual(deps.check(name), '')
                find.assert_called_once_with(name)
                self.assertEqual(deps.check(name), 'missing')
        run.assert_not_called()

    def test_cuda_requires_both_dlls(self):
        folder = Path.cwd()
        with patch.object(deps, 'CUDA_DIR', folder), patch.object(deps.os, 'get_exec_path', return_value=[]), \
                patch.object(deps.os.path, 'isfile', return_value=True) as exists, \
                patch.object(deps.ctypes, 'WinDLL', create=True) as load:
            deps._load_cuda_dlls()
            self.assertEqual([Path(call.args[0]).name for call in load.call_args_list],
                             ['cublas64_12.dll', 'cudnn64_9.dll'])
            exists.side_effect = [True, False]
            with self.assertRaises(FileNotFoundError):
                deps._load_cuda_dlls()

    def test_cuda(self):
        with patch.dict(sys.modules, ctranslate2=None):
            self.assertEqual(deps.check('cuda'), 'runtime')
        ct = Mock()
        with patch.dict(sys.modules, ctranslate2=ct), patch.object(deps.os, 'name', 'nt'), \
                patch.object(deps, '_load_cuda_dlls') as load:
            ct.get_cuda_device_count.return_value = 0
            self.assertEqual(deps.check('cuda'), 'no_gpu')
            ct.get_cuda_device_count.return_value = 1
            ct.get_supported_compute_types.return_value = {'float32'}
            self.assertEqual(deps.check('cuda'), 'runtime')
            ct.get_supported_compute_types.return_value.add('int8_float32')
            self.assertEqual(deps.check('cuda'), '')
            load.side_effect = OSError()
            self.assertEqual(deps.check('cuda'), 'runtime')


if __name__ == '__main__':
    unittest.main()
