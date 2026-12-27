"""Offscreen source selection with local synthetic video and isolated worker data."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pysubs2

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from PySide6.QtCore import QProcess, Qt
from PySide6.QtTest import QTest

import subtitle_gui as gui
from dependency_ui import CHECKS
from embedded_subtitles import Track
from subtitle_paths import FF, PROBE


class DesktopSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.sample = base / 'sample.mkv'
        for name, text in [('main', 'Morning.'), ('sdh', '[Birds]')]:
            (base / (name + '.srt')).write_text('1\n00:00:00,200 --> 00:00:01,400\n' + text + '\n', 'utf8')
        subprocess.run([FF, '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'color=size=160x90:d=2',
                        '-i', base / 'main.srt', '-i', base / 'sdh.srt', '-map', '0:v', '-map', '1:s', '-map', '2:s',
                        '-c:v', 'mpeg4', '-c:s', 'srt', '-metadata:s:s:0', 'language=eng',
                        '-metadata:s:s:1', 'language=eng', '-metadata:s:s:1', 'title=English SDH',
                        '-disposition:s:0', 'default', '-disposition:s:1', '0', cls.sample], check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / 'clip.mkv'
        shutil.copyfile(self.sample, self.video)
        self.state = self.root / 'desktop.json'
        patch.object(gui, 'MODEL', None).start()
        patch.object(gui, 'system_language', return_value='zh').start()
        patch('download_model.ROOT', self.root).start()
        self.addCleanup(patch.stopall)
        self.w = self.window()

    def window(self):
        w = gui.SubtitleWindow(self.state)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.scanner.shutdown)
        w.dependencies.apply(dict.fromkeys(CHECKS, ''))
        w.show()
        QTest.qWait(1)  # Release earlier windows before opening a native popup.
        return w

    def wait_scan(self, w):
        deadline = time.monotonic() + 8
        while w.scanner.active is not None and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(w.scanner.active)

    def test_immediate_start_reads_embedded_and_exports_chinese_without_model(self):
        w = self.w
        shutil.copytree(gui.APP, self.root / 'app', ignore=shutil.ignore_patterns('__pycache__'))
        glossary = self.root / 'library.json'
        glossary.write_text(json.dumps(dict(name='Sample', language='zh', phrases={'Morning.': '早上好。'})), 'utf8')
        w.add_resource(w.scene, glossary)
        w.language.choices['zh'].trigger()
        w.language.choices['source'].trigger()
        w.format.setCurrentIndex(w.format.findData('srt'))
        env = w.process.processEnvironment()
        env.insert('PATH', os.pathsep.join([str(FF.parent), str(PROBE.parent)]))
        env.remove('SUBTITLE_MODEL')
        w.process.setProcessEnvironment(env)
        with patch.object(gui, 'APP', self.root / 'app'):
            w.add([self.video])
            w.start.click()
            self.assertTrue(w.waiting)
            self.wait_scan(w)
            self.assertIsNone(w.guide)
            if w.current:
                self.assertTrue(w.process.waitForFinished(10000))
            task, = w.items()
            self.assertTrue(task.data(1, gui.ROLE), task.text(3))
            self.assertEqual(task.child(0).text(0), '提取内挂字幕')
            cue, = pysubs2.load(task.data(3, gui.ROLE), encoding='utf8')
            self.assertEqual((cue.start, cue.end, cue.plaintext), (200, 1400, '早上好。'))

    def test_external_file_button_track_menu_override_and_restore(self):
        w = self.w
        other = self.video.with_suffix('.en.srt')
        other.touch()
        w.add([self.video])
        task, = w.items()
        self.assertIn(other.name, task.text(3))
        self.assertIsNone(w.scanner.active)
        with patch.object(gui.QFileDialog, 'getOpenFileName', return_value=(str(other), '')) as picker:
            w.set_source.click()
            picker.assert_called_once()
        self.assertEqual(task.manual, str(other))
        menu = w.set_source.menu()
        menu.popup(w.set_source.mapToGlobal(w.set_source.rect().bottomLeft()))
        self.wait_scan(w)
        selected = next(a for a in menu.actions() if 'SDH' in a.text())
        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(selected).center())
        self.assertEqual(task.manual, 2)
        self.assertIn('SDH', task.text(3))
        self.assertEqual(gui.preferences(w.state)['pending'][0]['subtitle_track'], 2)
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        restored = self.window()
        self.wait_scan(restored)
        task, = restored.items()
        self.assertEqual(task.manual, 2)
        self.assertIn('Selected track #2', task.text(3))
        with patch.object(restored.process, 'start') as start:
            restored.start.click()
            args = start.call_args.args[1]
            self.assertEqual(args[args.index('--subtitle-track') + 1], '2')
            self.assertNotIn('--english', args)
            restored.stop()
            restored.finished(1, QProcess.CrashExit)
        restored.auto_source.click()
        self.assertIsNone(task.manual)
        self.assertIn(other.name, task.text(3))
        restored.show_sources()
        next(a for a in restored.set_source.menu().actions() if a.text() == 'Transcribe audio').trigger()
        self.assertEqual(task.source_options(), {'transcribe': True})
        restored.start.click()
        self.assertTrue(restored.guide.speech)
        restored.guide.reject()

    def test_cancel_wait_and_batch_discard(self):
        w = self.w
        for i in range(3):
            shutil.copyfile(self.video, self.root / f'{i}.mkv')
        with patch.object(w.process, 'start') as start:
            w.add([self.root])
            w.start.click()
            w.start.click()
            self.assertFalse(w.waiting)
            w.remove_selected()
            self.wait_scan(w)
            self.assertTrue(all('#1' in task.text(3) for task in w.items()))
            start.assert_not_called()
            w.clear_queue()
            w.add([self.root])
            w.clear_queue()
            self.app.processEvents()
            self.assertFalse(w.items())
            self.assertEqual(w.scanner.worker.state(), QProcess.NotRunning)

    def test_manual_zero_forced_and_bitmap_with_language_change(self):
        w = self.w
        w.add([self.video])
        self.wait_scan(w)
        item, = w.items()
        item.tracks = [Track(0, 'en', 'ass', forced=True), Track(2, 'zh', 'hdmv_pgs_subtitle')]
        w.source_language.setCurrentIndex(w.source_language.findData('zh'))
        w.language.choices['zh'].trigger()
        self.assertFalse(w.targets)
        w.show_sources()
        menu = w.set_source.menu()
        self.assertFalse(menu.actions()[-1].isEnabled())
        next(a for a in menu.actions() if a.text().startswith('#0')).trigger()
        self.assertEqual(item.source_options(), {'subtitle_track': 0})
        self.assertTrue(w.auto_source.isVisible())
        self.assertFalse(w.ai_settings.isHidden())
        self.assertTrue(w.service_note.isVisible())
        self.assertEqual(w.targets, {'zh'})
        w.auto_source.click()
        self.assertIn('语音识别', item.text(3))
        self.assertFalse(w.targets)

    def test_missing_ffprobe_repairs_before_model_prompt(self):
        w = self.w
        with patch('desktop_sources.tool', return_value=self.root / 'absent'):
            w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(ffprobe='missing'))
            w.add([self.video])
            self.wait_scan(w)
            w.start.click()
            self.assertFalse(w.guide.speech)
        with patch.object(w.process, 'start') as worker:
            w.dependencies.apply(dict.fromkeys(CHECKS, ''))
            w.guide.done_button.click()
            self.wait_scan(w)
            worker.assert_called_once()
            self.assertIsNone(w.guide)
            w.stop()
            w.finished(1, QProcess.CrashExit)
