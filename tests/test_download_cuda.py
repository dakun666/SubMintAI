import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import download_cuda as gpu


class DownloadTests(unittest.TestCase):
    def test_extract_only_verified_libraries(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('nvidia/test/bin/library.dll', b'mock')
            z.writestr('../other.dll', b'ignore')
        data = buf.getvalue()
        package = ('test.whl', hashlib.sha256(data).hexdigest(), len(data), 'test', ('library.dll',))
        with tempfile.TemporaryDirectory() as tmp, patch.object(gpu, 'WHEELS', (package,)), \
                patch('download_archive.urllib.request.urlopen') as fetch, redirect_stdout(io.StringIO()):
            root = Path(tmp)
            fetch.return_value = io.BytesIO(data)
            gpu.download(root / 'valid')
            self.assertEqual((root / 'valid/library.dll').read_bytes(), b'mock')
            self.assertFalse((root / 'other.dll').exists())
            for i, bad in enumerate((data[:-1], data + b'x', data[:-1] + b'x')):
                fetch.return_value = io.BytesIO(bad)
                folder = root / str(i)
                with self.assertRaises(ValueError):
                    gpu.download(folder)
                self.assertEqual(list(folder.iterdir()), [])
