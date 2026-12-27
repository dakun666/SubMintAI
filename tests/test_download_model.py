import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import download_model as model


class ModelDownload(unittest.TestCase):
    def test_bytes_include_cached_files_and_resumed_transfer(self):
        from huggingface_hub import file_download
        from faster_whisper import utils
        files = {'config.json': b'{}', 'tokenizer.json': b'{}', 'model.bin': b'x' * 996}
        info = SimpleNamespace(sha='revision', siblings=[
            SimpleNamespace(rfilename=name, size=len(data)) for name, data in files.items()])

        def transfer(repo, filename, *, revision, local_dir, token, tqdm_class=None):
            self.assertFalse(token)
            self.assertEqual(revision, info.sha)
            path = Path(local_dir) / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            if filename == 'model.bin':
                with tqdm_class(total=996, initial=196) as progress:
                    progress.update(300)
                    progress.update(500)
            path.write_bytes(files[filename])
            return path

        def legacy(repo, filename, **kwargs):
            return transfer(repo, filename, tqdm_class=file_download._get_progress_bar_context, **kwargs)

        for method in (transfer, legacy):
            with self.subTest(method=method.__name__), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(model, 'ROOT', Path(tmp)), patch('huggingface_hub.HfApi.model_info', return_value=info), \
                    patch.object(file_download, '_get_progress_bar_context', create=True) as original, \
                    patch('huggingface_hub.hf_hub_download', method), \
                    patch.object(model, 'time', SimpleNamespace(monotonic=iter(range(100)).__next__)), \
                    redirect_stdout(io.StringIO()) as events:
                self.assertEqual(model.download('tiny'), model.download_folder('tiny'))
                self.assertIs(file_download._get_progress_bar_context, original)
                rows = list(map(json.loads, events.getvalue().splitlines()))
                self.assertTrue(all(row['total'] == 1000 for row in rows))
                self.assertIn({'done': 200, 'total': 1000, 'percent': 20}, rows)
                self.assertIn({'done': 500, 'total': 1000, 'percent': 50}, rows)
                self.assertEqual(rows[-1], {'done': 1000, 'total': 1000, 'percent': 99})
