import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QTreeWidgetItem, QWidget
import setup_guide as guide


class SetupGuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / 'clip.mp4'
        self.video.touch()
        self.item = QTreeWidgetItem()
        self.item.setData(0, Qt.UserRole, str(self.video))
        self.w = w = QWidget()
        self.addCleanup(w.deleteLater)
        w.t = lambda zh, en: en
        w.source_language = Mock()
        w.source_language.currentData.return_value = 'auto'
        w.dependencies = Mock(results={}, gpus=[])
        w.dependencies.media_missing.return_value = False
        w.model, w.more, w.download_model, w.choose_model = Mock(), Mock(), Mock(), Mock()
        w.model.currentData.return_value = None
        default = patch.object(guide, 'MODEL', None)
        default.start()
        self.addCleanup(default.stop)

    def test_sidecars_and_manual_sources_bypass_setup(self):
        self.w.dependencies.media_missing.return_value = True
        with patch.object(guide, '_ask') as ask:
            self.assertTrue(guide.ensure_ready(self.w, []))
            self.video.with_suffix('.eng.ass').touch()
            self.assertTrue(guide.ensure_ready(self.w, [self.item]))
            self.w.source_language.currentData.return_value = 'ja'
            self.video.with_suffix('.ja.srt').touch()
            self.assertTrue(guide.ensure_ready(self.w, [self.item]))
            self.w.source_language.currentData.return_value = 'zh'
            self.video.with_suffix('.zh.srt').touch()
            self.item.setData(2, Qt.UserRole, str(self.root / 'manual.srt'))
            self.assertTrue(guide.ensure_ready(self.w, [self.item]))
            ask.assert_not_called()
            self.item.setData(2, Qt.UserRole, None)
            self.assertFalse(guide.ensure_ready(self.w, [self.item]))
            ask.assert_called_once()

    def test_cancel_and_more_do_not_download(self):
        w = self.w
        w.model.currentData.return_value = str(self.root / 'invalid')
        with patch.object(guide, '_ask', side_effect=[None, 2, 1]):
            for _ in range(3):
                self.assertFalse(guide.ensure_ready(w, [self.item]))
        w.more.setChecked.assert_called_once_with(True)
        w.choose_model.assert_called_once_with()
        w.download_model.assert_not_called()

    def test_mixed_queue_continues_after_valid_import(self):
        manual = QTreeWidgetItem()
        manual.setData(2, Qt.UserRole, str(self.root / 'manual.ass'))
        for file in ('config.json', 'tokenizer.json', 'model.bin'):
            (self.root / file).write_bytes(b'{}')
        w = self.w
        w.choose_model.side_effect = lambda: setattr(w.model.currentData, 'return_value', str(self.root))
        with patch.object(guide, '_ask', return_value=1):
            self.assertTrue(guide.ensure_ready(w, [manual, self.item]))
        w.choose_model.assert_called_once_with()
        w.download_model.assert_not_called()

    def test_download_is_explicit_and_requires_a_valid_result(self):
        w = self.w
        w.dependencies.gpus = ['amd']
        with patch.object(guide, '_ask', return_value=0):
            self.assertFalse(guide.ensure_ready(w, [self.item]))
            w.download_model.assert_called_once_with('small')
            w.dependencies.results['whisper_cpp'] = ''
            (self.root / 'ggml-small.bin').write_bytes(b'lmggmock')
            w.download_model.side_effect = lambda _: setattr(w.model.currentData, 'return_value', str(self.root))
            self.assertTrue(guide.ensure_ready(w, [self.item]))
            w.download_model.assert_called_with('ggml-small')

    def test_missing_tools_allow_cache_or_setup(self):
        w = self.w
        (self.root / 'ggml-small.bin').write_bytes(b'lmggmock')
        w.model.currentData.return_value = str(self.root)
        w.dependencies.results = {'whisper_cpp': 'missing', 'codex': 'missing'}
        w.dependencies.media_missing.return_value = True
        with patch.object(guide, '_ask', side_effect=[0, 1]) as ask:
            self.assertFalse(guide.ensure_ready(w, [self.item]))
            w.dependencies.details.assert_called_once_with()
            self.assertIn('FFmpeg, whisper.cpp', ask.call_args.args[1])
            self.assertTrue(guide.ensure_ready(w, [self.item]))
            w.dependencies.media_missing.return_value = False
            w.dependencies.results['whisper_cpp'] = ''
            self.assertTrue(guide.ensure_ready(w, [self.item]))

    def test_model_prompt_defaults_to_cancel(self):
        def cancel(dialog):
            self.assertEqual(dialog.defaultButton().text(), 'Cancel')
            self.assertEqual(len(dialog.buttons()), 4)
            dialog.defaultButton().click()

        with patch.object(QMessageBox, 'exec', cancel):
            self.assertFalse(guide.ensure_ready(self.w, [self.item]))
        self.w.download_model.assert_not_called()
