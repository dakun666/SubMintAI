import io
import json
from pathlib import Path
import sys
import tempfile
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import download_model
from fast_asr import RATE, transcribe
from subtitle_library import validate_model


class GGML(unittest.TestCase):
    def test_only_selected_weights(self):
        filename = 'ggml-large-v3-turbo.bin'
        info = SimpleNamespace(sha='abc', siblings=[SimpleNamespace(rfilename=f, size=8)
                               for f in (filename, 'ggml-base.bin', 'model.bin')])

        def download(repo, name, *, revision, local_dir, token):
            self.assertEqual((repo, name, revision), ('ggerganov/whisper.cpp', filename, info.sha))
            local_dir.mkdir(parents=True)
            path = local_dir/name
            path.write_bytes(b'lmgg1234')
            return path

        with tempfile.TemporaryDirectory() as tmp, patch.object(download_model, 'ROOT', Path(tmp)), \
                patch('huggingface_hub.HfApi.model_info', return_value=info), \
                patch('huggingface_hub.hf_hub_download', download), redirect_stdout(io.StringIO()) as output:
            folder = download_model.download(filename[:-4])
            self.assertEqual(json.loads(output.getvalue().splitlines()[-1])['total'], 8)
            self.assertEqual([p.name for p in folder.iterdir()], [filename])
            (folder/'model.bin').touch()
            with self.assertRaisesRegex(ValueError, 'separate folder'):
                validate_model(folder)
            (folder/'model.bin').unlink()
            (folder/filename).write_bytes(b'not GGML')
            with self.assertRaisesRegex(ValueError, 'Invalid'):
                validate_model(folder)

    def test_checkpoint_and_backend(self):
        audio = [(offset, np.zeros(RATE, dtype='float32'), 2) for offset in (0, RATE)]
        decoder = Mock(return_value=('ja', [dict(start=0., end=1., text='今日は')], 'Metal'))
        with tempfile.TemporaryDirectory() as tmp, patch('fast_asr._audio', return_value=audio), \
                patch.dict(sys.modules, whisper_cpp=SimpleNamespace(decode=decoder),
                           faster_whisper=None, ctranslate2=None), \
                patch('fast_asr.check', side_effect=AssertionError):
            folder = Path(tmp)
            weights = folder/'ggml-small.bin'
            weights.write_bytes(b'lmgg1234')
            progress = Mock()
            def run():
                return list(transcribe(None, folder, progress, model_dir=folder, hotwords='Tokyo'))
            rows = run()
            self.assertEqual([item['start'] for item in rows], [0, 1])
            self.assertEqual(decoder.call_args.args[2:], ('ja', 'Tokyo'))
            progress.assert_any_call(0, 2, 'whisper.cpp · Metal')
            self.assertEqual(run(), rows)
            self.assertEqual(decoder.call_count, 2)
            weights.write_bytes(b'lmgg56789')
            run()
            self.assertEqual(decoder.call_count, 4)
