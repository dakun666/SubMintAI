import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import dependency_check as deps
import subtitle_paths as paths


class DependencyChecks(unittest.TestCase):
    def test_whisper_cpp_reports_cli_status(self):
        for status in ('', 'missing', 'broken'):
            with patch('whisper_cpp.probe', return_value=status):
                self.assertEqual(deps.check('whisper_cpp'), status)

    def test_local_tools_use_native_names(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(paths,'LOCAL_FFMPEG',Path(folder)):
            for platform, suffix in [('win32','.exe'), ('darwin',''), ('linux','')]:
                with patch.object(sys, 'platform',platform):
                    for name in ('ffmpeg','ffprobe'):
                        local = Path(folder)/(name+suffix)
                        local.touch()
                        self.assertEqual(paths.tool(name), local)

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

    @patch.object(sys, 'platform', 'win32')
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

    def test_macos_cpu_linux_cuda(self):
        with patch.object(sys,'platform','darwin'), patch.dict(sys.modules, ctranslate2=None):
            self.assertEqual(deps.check('cuda'), 'no_gpu')
        ct = Mock()
        ct.get_cuda_device_count.return_value = 1
        ct.get_supported_compute_types.return_value = {'int8_float32'}
        with patch.object(sys,'platform','linux'), patch.dict(sys.modules, ctranslate2=ct), \
                patch.object(deps.os,'name','posix'), patch.object(deps.ctypes,'CDLL') as load:
            self.assertEqual(deps.check('cuda'), '')
            self.assertEqual([c.args[0] for c in load.call_args_list], ['libcublas.so.12','libcudnn.so.9'])
            load.side_effect = OSError()
            self.assertEqual(deps.check('cuda'), 'runtime')


if __name__ == '__main__':
    unittest.main()
