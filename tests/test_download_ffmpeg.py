import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import download_ffmpeg as ff
import subtitle_paths as paths


class FFmpegDownloadTests(unittest.TestCase):
    def test_verified_pair_and_paths(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as archive:
            for name in ('ffmpeg', 'ffprobe', 'ffplay'):
                archive.writestr(f'{ff.BUILD}/bin/{name}.exe', name)
            archive.writestr(f'{ff.BUILD}/LICENSE', 'license')
        content = data.getvalue()
        with tempfile.TemporaryDirectory() as work, patch('download_archive.urllib.request.urlopen') as fetch, \
                patch.multiple(ff, SHA256=hashlib.sha256(content).hexdigest(), SIZE=len(content)), \
                patch.object(ff, '_version', return_value='') as check, redirect_stdout(io.StringIO()):
            target = Path(work)/'ffmpeg'
            fetch.return_value = io.BytesIO(content)
            ff.download(target)
            self.assertEqual(check.call_args_list, [call(name, target/(name+'.exe')) for name in ff.TOOLS])
            self.assertEqual({p.name for p in target.iterdir()}, {'ffmpeg.exe','ffprobe.exe','LICENSE'})
            with patch.object(paths, 'LOCAL_FFMPEG', target), patch.object(sys, 'platform', 'win32'):
                for name in ff.TOOLS:
                    self.assertEqual(paths.tool(name), target/(name+'.exe'))
            fetch.return_value = io.BytesIO(content)
            check.side_effect = ['', 'broken']
            with self.assertRaises(RuntimeError):
                ff.download(Path(work)/'bad')
            check.reset_mock()
            fetch.return_value = io.BytesIO(b'x' * len(content))
            with self.assertRaises(ValueError):
                ff.download(Path(work)/'invalid')
            check.assert_not_called()
