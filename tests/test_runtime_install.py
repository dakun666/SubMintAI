import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import runtime_install as runtime


class RuntimeInstall(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        self.ffmpeg = self.folder / 'ffmpeg'
        self.cuda = self.folder / 'cuda-runtime'
        paths = patch.multiple(runtime, LOCAL_FFMPEG=self.ffmpeg, LOCAL_CUDA=self.cuda, CUDA_DIR=self.cuda)
        paths.start()
        self.addCleanup(paths.stop)
        build = patch('sysconfig.get_platform', return_value='win-amd64')
        self.build = build.start()
        self.addCleanup(build.stop)
        disk = patch('shutil.disk_usage')
        self.disk = disk.start()
        self.disk.return_value.free = 4_000_000_000
        self.addCleanup(disk.stop)

    @patch('runtime_install.subprocess.run')
    def test_cuda_license_free_space_and_cli_progress(self, run):
        with self.assertRaisesRegex(RuntimeError, 'NVIDIA license'):
            runtime.install_runtime('cuda')
        self.disk.return_value.free = 100
        with self.assertRaisesRegex(RuntimeError, '3000 MB'):
            runtime.install_runtime('cuda', accept_nvidia_license=True)
        run.assert_not_called()
        self.disk.return_value.free = 4_000_000_000

        def download(command):
            self.assertEqual(command[:2], [sys.executable, str(Path(runtime.__file__).with_name('download_cuda.py'))])
            (Path(command[2]) / 'cuda-runtime').mkdir()
            return subprocess.CompletedProcess(command, 0)

        # The mock only accepts argv, so capturing or suppressing progress would fail.
        run.side_effect = download
        self.assertEqual(runtime.install_runtime('cuda', accept_nvidia_license=True), self.cuda)
        with self.assertRaisesRegex(RuntimeError, 'installation exists'):
            runtime.install_runtime('cuda', accept_nvidia_license=True)
        run.assert_called_once()

    @patch('runtime_install.subprocess.run')
    def test_manual_setup_never_starts_an_installer(self, run):
        for platform, tool, message in [('darwin', 'ffmpeg', 'brew install ffmpeg'),
                                        ('darwin', 'cuda', 'CPU'), ('linux', 'ffmpeg', 'apt install ffmpeg'),
                                        ('linux', 'cuda', 'LD_LIBRARY_PATH')]:
            self.build.return_value = platform
            with patch.object(runtime, 'sys', platform=platform), self.assertRaisesRegex(RuntimeError, message):
                runtime.install_runtime(tool)
        run.assert_not_called()

    def test_failed_swap_restores_existing_ffmpeg(self):
        self.ffmpeg.mkdir()
        previous = self.ffmpeg / 'previous'
        previous.touch()
        rename = Path.rename

        def failed_swap(source, target):
            if source.parent.name.startswith('install-'):
                raise PermissionError('locked')
            return rename(source, target)

        def download(script, work):
            (Path(work) / 'ffmpeg').mkdir()
            return 1

        with patch.object(Path, 'rename', failed_swap), self.assertRaisesRegex(PermissionError, 'locked'):
            runtime.install_runtime('ffmpeg', run_download=download)
        self.assertTrue(previous.exists())
        self.assertEqual(list(self.folder.iterdir()), [self.ffmpeg])
