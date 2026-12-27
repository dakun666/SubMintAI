"""Drive the real setup page offline, using only temporary model directories."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

import download_model
import subtitle_gui as gui
from dependency_ui import CHECKS


class SetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / 'desktop.json'
        self.video = self.root / 'clip.mp4'
        self.video.touch()
        patch.object(gui, 'MODEL', None).start()
        patch.object(download_model, 'ROOT', self.root).start()
        patch.object(gui, 'system_language', return_value='en').start()
        self.addCleanup(patch.stopall)
        self.w = self.window()
        self.worker = patch.object(self.w.process, 'start').start()
        self.download = patch.object(self.w, 'run_download', return_value=0).start()
        self.ready = dict.fromkeys(CHECKS, '')
        self.w.dependencies.apply(self.ready)

    def window(self):
        w = gui.SubtitleWindow(self.state)
        self.addCleanup(w.deleteLater)
        w.show()
        self.app.processEvents()
        return w

    def model(self, name='small'):
        path = download_model.download_folder(name)
        path.mkdir(parents=True, exist_ok=True)
        if name.startswith('ggml-'):
            (path / (name + '.bin')).write_bytes(b'lmggmock')
        else:
            for filename in ('config.json', 'tokenizer.json', 'model.bin'):
                (path / filename).write_bytes(b'{}')
        return path

    def test_skip_while_scanning_is_persistent_and_reopenable(self):
        w = self.w
        with patch.object(w.dependencies, 'scan') as scan, patch.object(
                w.dependencies.worker, 'state', return_value=gui.QProcess.Running):
            w.prepare()
            scan.assert_called_once()
            self.assertTrue(w.guide.isVisible())
            self.assertIn('Checking', w.guide.media_status.text())
            self.assertFalse(w.guide.done_button.isEnabled())
            w.guide.skip.click()
            self.assertIsNone(w.guide)
            w.add([self.video])
            self.video.with_suffix('.eng.ass').touch()
            w.start.click()
            self.worker.assert_called_once()
            w.stop()
            w.finished(1, gui.QProcess.CrashExit)
        restored = self.window()
        with patch.object(restored.dependencies, 'scan'):
            restored.prepare()
            self.assertIsNone(restored.guide)
            restored.ui_language.setCurrentIndex(restored.ui_language.findData('zh'))
            restored.settings_button.click()
            restored.quick_setup.click()
            self.assertEqual('稍后设置', restored.guide.skip.text())
            restored.guide.skip.click()
        self.download.assert_not_called()

    def test_existing_download_is_selected_only_on_confirmation(self):
        folder = self.model('base')
        download_model.download_folder('tiny').mkdir()
        w = self.w
        w.show_setup()
        self.assertEqual(str(folder), w.guide.models_box.currentData())
        self.assertEqual(w.guide.models_box.count(), 1)
        self.assertFalse(w.guide.download.isVisible())
        self.assertIn(str(folder), w.guide.model_path.toolTip())
        self.assertIsNone(w.model.currentData())
        w.guide.done_button.click()
        self.assertEqual(self.window().options()['model_dir'], str(folder))
        self.download.assert_not_called()

    def test_explicit_download_cancel_failure_retry_and_review(self):
        w = self.w
        w.dependencies.apply(dict(self.ready, gpus=['amd'], whisper_cpp='missing'))
        w.add([self.video])
        w.start.click()
        guide = w.guide
        self.assertEqual('small', guide.recommended)
        self.download.assert_not_called()
        with patch.object(QMessageBox, 'warning') as warning:
            guide.download.click()
            warning.assert_not_called()
            self.assertFalse(guide.done_button.isEnabled())
            self.download.return_value = 2
            guide.download.click()
            warning.assert_called_once()
            self.assertTrue(guide.isVisible())
            self.download.return_value = 1
            guide.download.click()
            self.assertEqual(2, warning.call_count)
            self.assertFalse(guide.done_button.isEnabled())

        def install(label, script, name):
            self.assertEqual((script, name), ('download_model.py', 'small'))
            self.model(name)
            return 1

        self.download.side_effect = install
        guide.download.click()
        self.assertTrue(guide.done_button.isEnabled())
        self.assertEqual(guide.models_box.currentText(), 'small')
        self.worker.assert_not_called()
        guide.done_button.click()
        args = self.worker.call_args.args[1]
        self.assertEqual(args[args.index('--model-dir') + 1], str(download_model.download_folder('small')))
        self.assertIsNone(w.guide)

    def test_media_install_recheck_and_one_click_use(self):
        self.model()
        w = self.w
        w.dependencies.apply(dict(self.ready, ffprobe='broken', cuda='runtime'))
        with patch('sysconfig.get_platform', return_value='win-amd64'), patch.object(w, 'download_ffmpeg') as install:
            w.show_setup()
            guide = w.guide
            self.assertTrue(guide.install.isVisible())
            self.assertIn('ffmpeg', guide.media_path.toolTip())
            self.assertFalse(guide.done_button.isEnabled())
            guide.install.click()
            install.assert_called_once()
            w.dependencies.apply(dict(self.ready, cuda='runtime', codex='missing'))
            self.assertFalse(guide.install.isVisible())
            self.assertTrue(guide.done_button.isEnabled())
            guide.done_button.click()
            self.assertIsNone(w.guide)
        self.download.assert_not_called()

    def test_missing_engine_cache_and_cpu_alternative(self):
        self.model('ggml-small')
        w = self.w
        w.dependencies.apply(dict(self.ready, whisper_cpp='missing', ffmpeg='missing'))
        w.add([self.video])
        w.start.click()
        self.assertTrue(w.guide.engine.isVisible() and w.guide.fallback.isVisible())
        self.assertEqual(w.guide.fallback.text(), 'Download small')
        self.assertIn(str(download_model.download_folder('small')), w.guide.fallback_path.toolTip())
        self.assertTrue(w.guide.cache.isVisible())
        self.assertFalse(w.guide.done_button.isEnabled())
        w.guide.cache.click()
        self.worker.assert_called_once()
        self.download.assert_not_called()

    def test_platform_guidance_and_ggml_recommendation(self):
        w = self.w
        w.dependencies.apply(dict(self.ready, ffmpeg='missing', gpus=['apple']))
        for platform, hint in [('darwin', 'brew install ffmpeg'), ('linux', 'package manager')]:
            with patch('sysconfig.get_platform', return_value=platform), patch('setup_guide.sys', platform=platform):
                w.show_setup()
                self.assertFalse(w.guide.install.isVisible())
                self.assertIn(hint, w.guide.manual.text())
                self.assertIn('ggml-small', w.guide.download.text())
                w.guide.skip.click()
        self.download.assert_not_called()

    def test_manual_override_reset_and_mixed_batch(self):
        w = self.w
        w.dependencies.apply(dict(self.ready, ffmpeg='missing'))
        w.add([self.video])
        subtitle = self.root / 'talk.srt'
        subtitle.touch()
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(subtitle), '')):
            w.set_source.click()
        self.assertIn('talk.srt', w.items()[0].text(3))
        self.assertTrue(w.auto_source.isVisible())
        w.auto_source.click()
        self.assertIsNone(w.items()[0].data(2, gui.ROLE))
        self.video.with_suffix('.ja.srt').touch()
        w.source_language.setCurrentIndex(w.source_language.findData('ja'))
        self.assertIn('clip.ja.srt', w.items()[0].text(3))
        another = self.root / 'other.mp4'
        another.touch()
        w.add([another])
        w.start.click()
        self.assertTrue(w.guide.speech)
        self.worker.assert_not_called()
        folder = self.model('tiny')
        with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(folder)):
            w.guide.browse.click()
        self.assertFalse(w.guide.done_button.isEnabled())
        w.dependencies.apply(self.ready)
        w.guide.done_button.click()
        self.assertEqual(len(w.pending), 1)
        self.worker.assert_called_once()
        self.assertTrue(subtitle.exists())
        self.download.assert_not_called()
