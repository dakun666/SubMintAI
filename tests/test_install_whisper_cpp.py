import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import install_whisper_cpp as installer


class InstallWhisperCpp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / '.submint/whisper.cpp'
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as package:
            package.writestr(f'whisper.cpp-{installer.VERSION}/LICENSE', b'test')
        self.data = archive.getvalue()
        for change in (
                patch.multiple(installer, ROOT=self.root, SHA256=hashlib.sha256(self.data).hexdigest(),
                               SIZE=len(self.data)),
                patch('install_whisper_cpp.shutil.which', side_effect=lambda name, **kw: name),
                patch('install_whisper_cpp.shutil.disk_usage'),
                patch('install_whisper_cpp.urllib.request.urlopen', side_effect=lambda *a, **kw: io.BytesIO(self.data)),
                patch('install_whisper_cpp.probe', return_value='')):
            change.start()
            self.addCleanup(change.stop)
        installer.shutil.disk_usage.return_value.free = 3_000_000_000

    def test_backends_build_and_verify_before_publish(self):
        for system, arch, backend in [('win32', 'AMD64', 'VULKAN'), ('linux', 'x86_64', 'VULKAN'),
                                      ('darwin', 'arm64', 'METAL')]:
            output = io.StringIO()
            with self.subTest(system=system), patch.object(installer, 'ROOT', self.root / system), \
                    patch.object(sys, 'platform', system), patch('platform.machine', return_value=arch), \
                    patch.object(subprocess, 'run') as run, contextlib.redirect_stdout(output):
                (self.root / system).mkdir()
                name = 'whisper-cli.exe' if system == 'win32' else 'whisper-cli'

                def build(command, **kwargs):
                    if '--build' not in command:
                        return
                    folder = command[2] / 'bin'
                    if system == 'win32':
                        folder /= 'Release'
                    folder.mkdir(parents=True)
                    (folder / name).write_bytes(b'cli')

                run.side_effect = build
                exe = installer.install()
                self.assertEqual(exe.read_bytes(), b'cli')
                self.assertEqual(exe.parent, self.root / system / '.submint/whisper.cpp')
                self.assertEqual((exe.parent / 'LICENSE').read_bytes(), b'test')
                configure = run.call_args_list[0].args[0]
                self.assertIn(f'-DGGML_{backend}=ON', configure)
                self.assertIn('-DBUILD_SHARED_LIBS=OFF', configure)
                self.assertEqual('-DGGML_METAL_EMBED_LIBRARY=ON' in configure, backend == 'METAL')
                self.assertIn('whisper-cli', run.call_args_list[1].args[0])
                self.assertNotEqual(installer.probe.call_args.args[0], exe)
                progress = [json.loads(line)['percent'] for line in output.getvalue().splitlines()]
                self.assertEqual(progress, sorted(progress))
                self.assertEqual(progress[-1], 99)

    @patch('install_whisper_cpp._backend', return_value='VULKAN')
    @patch('subprocess.run')
    def test_rejects_corrupt_download_and_keeps_existing_files(self, run, _):
        self.data = b'x' * len(self.data)
        with self.assertRaisesRegex(ValueError, 'verification'), contextlib.redirect_stdout(io.StringIO()):
            installer.install()
        run.assert_not_called()
        self.assertFalse(self.dest.exists())
        self.dest.mkdir()
        (self.dest / 'mine').write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            installer.install()
        self.assertEqual((self.dest / 'mine').read_bytes(), b'keep')
        installer.urllib.request.urlopen.assert_called_once()

    @patch('install_whisper_cpp._backend', return_value='METAL')
    @patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, ['cmake']))
    def test_build_failure_leaves_no_partial_install(self, run, _):
        with self.assertRaises(subprocess.CalledProcessError), contextlib.redirect_stdout(io.StringIO()):
            installer.install()
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.dest.parent.iterdir()), [])
