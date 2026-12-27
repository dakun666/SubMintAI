"""Offline queue checks. The mock worker never invokes ASR or translation."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import subtitle_gui as gui


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / 'queue.json'
        self.window = gui.SubtitleWindow(self.state)
        self.addCleanup(self.window.deleteLater)
        self.window.show()
        self.app.processEvents()
        for filename in ['a/比赛.mp4', 'b/比赛.MKV', 'c.ts', 'other.txt']:
            path = self.root / filename
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.window.add([self.root, self.root / 'a/比赛.mp4'])
        self.worker = patch.object(self.window.process, 'start').start()
        self.addCleanup(patch.stopall)

    def emit(self, **data):
        payload = (json.dumps(data, ensure_ascii=False) + '\n').encode()
        with patch.object(self.window.process, 'readAllStandardOutput', side_effect=[payload[:12], payload[12:]]):
            self.window.read()
            self.window.read()

    def test_queue(self):
        w = self.window
        self.assertEqual(3, len(w.items()))
        self.assertEqual('SubMintAI', w.windowTitle())
        self.assertEqual('general', w.options()['scene'])
        self.assertEqual('auto', w.options()['source_language'])
        self.assertEqual('zh', w.options()['language'])
        self.assertTrue(w.secondary[0].isHidden())
        w.language.setCurrentIndex(w.language.findData('bilingual'))
        self.assertFalse(w.secondary[0].isHidden())
        w.queue.setCurrentItem(w.items()[1])
        w.move_item(-1)
        self.assertEqual('b', Path(w.items()[0].data(0, gui.ROLE)).parent.name)
        w.queue.setCurrentItem(w.items()[-1])
        w.remove_selected()
        self.assertEqual(2, len(w.items()))
        w.queue.setCurrentItem(w.items()[0])
        english = str(self.root / 'source.srt')
        with patch.object(gui.QFileDialog, 'getOpenFileName', return_value=(english, '')):
            w.choose_english()
        w.begin()
        w.begin()
        self.worker.assert_called_once()
        args = self.worker.call_args.args[1]
        self.assertEqual(english, args[args.index('--english') + 1])
        self.assertEqual(str(self.root / 'b'), args[args.index('--output') + 1])
        self.emit(stage='翻译', message='正在翻译', percent=44)
        self.assertEqual(44, w.bar.value())
        self.assertEqual('正在翻译', w.current.text(3))
        self.emit(stage='失败', message='登录失效', percent=0)
        w.finished(1, gui.QProcess.NormalExit)
        self.assertEqual('登录失效', w.items()[0].text(3))
        self.assertEqual(2, self.worker.call_count)
        self.assertNotIn('--english', self.worker.call_args.args[1])
        self.emit(stage='已跳过', message='成品已校验', percent=100, output='字幕.ass')
        w.finished(0, gui.QProcess.NormalExit)
        self.assertEqual('已跳过', w.items()[1].text(1))
        self.assertTrue(w.start.isEnabled())
        restored = gui.SubtitleWindow(self.state)
        self.addCleanup(restored.deleteLater)
        self.assertEqual(1, len(restored.items()))
        self.assertEqual(english, restored.items()[0].data(2, gui.ROLE))
        w.begin()
        self.emit(stage='完成', message='成功', percent=100, output='字幕.ass')
        w.finished(0, gui.QProcess.NormalExit)
        self.assertFalse(w.start.isEnabled())
        self.assertEqual([], gui.preferences(self.state)['pending'])

    def test_source_language_and_scene(self):
        w = self.window
        self.assertIn('.orig', w.note.text())
        self.assertEqual(['auto', 'en', 'ja', 'ko', 'fr', 'de', 'es', 'zh'],
                         [w.source_language.itemData(i) for i in range(w.source_language.count())])
        w.scene.setCurrentIndex(w.scene.findData('f1'))
        self.assertEqual('auto', w.source_language.currentData())
        w.source_language.setCurrentIndex(w.source_language.findData('ja'))
        self.assertIn('.ja', w.note.text())
        self.assertNotIn('.en', w.note.text())
        w.language.setCurrentIndex(w.language.findData('en'))
        self.assertEqual('仅原文', w.language.currentText())
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('f1', args[args.index('--scene') + 1])
        self.assertEqual('ja', args[args.index('--source-language') + 1])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = gui.SubtitleWindow(self.state)
        self.addCleanup(restored.deleteLater)
        self.assertEqual(w.options(), restored.options())

    def test_folder_filters_generated_mkv(self):
        generated = [self.root / ('race' + suffix.upper()) for suffix in gui.EXPORTS]
        for path in generated:
            path.touch()
        self.assertEqual(3, len(list(gui.videos([self.root]))))
        self.assertEqual(generated, list(gui.videos(generated)))

    def test_model_and_library_paths(self):
        w = self.window
        model = self.root / 'my-whisper'
        model.mkdir()
        (model / 'model.bin').write_bytes(b'mock')
        for name in ('config.json', 'tokenizer.json'):
            (model / name).write_text('{}', encoding='utf8')
        library = self.root / 'workshop.json'
        library.write_text('{"name":"Workshop","terms":{"mill":"铣床"}}', encoding='utf8')
        with patch.object(gui.QFileDialog, 'getOpenFileName', return_value=(str(library), '')), \
             patch.object(gui.QFileDialog, 'getExistingDirectory', return_value=str(model)):
            w.choose_model()
            w.choose_library()
            w.choose_library()
            self.assertEqual(3, w.scene.count())
            self.assertEqual('Workshop', w.scene.currentText())
            self.assertEqual('my-whisper', w.model.currentText())
            self.assertEqual([str(library)], gui.preferences(self.state)['libraries'])
            self.assertEqual([str(model)], gui.preferences(self.state)['models'])
            w.begin()
            args = self.worker.call_args.args[1]
            self.assertEqual(str(model), args[args.index('--model-dir') + 1])
            self.assertEqual('general', args[args.index('--scene') + 1])
            self.assertEqual(str(library), args[args.index('--library') + 1])
            w.stop()
            w.finished(1, gui.QProcess.CrashExit)
            restored = gui.SubtitleWindow(self.state)
            self.addCleanup(restored.deleteLater)
            self.assertEqual(w.options(), restored.options())
            restored.model.setCurrentIndex(0)
            restored.scene.setCurrentIndex(1)
            self.assertNotIn('model_dir', restored.options())
            self.assertNotIn('library', restored.options())
            self.assertEqual('f1', restored.options()['scene'])
            restored.scene.setCurrentIndex(2)
            self.assertEqual(str(library), restored.options()['library'])
        with patch.object(gui.QMessageBox, 'warning') as warning:
            w.add_resource(w.model, self.root / 'missing-model')
            w.add_resource(w.scene, self.root / 'missing-file.json')
            self.assertEqual(2, warning.call_count)
            self.assertEqual(str(model), w.model.currentData())
            self.assertEqual(str(library), w.scene.currentData())

    def test_pause(self):
        w = self.window
        w.begin()
        self.emit(stage='识别', message='处理中', percent=20,
                  steps=[dict(name='识别', status='进行中', seconds=15, percent=20, detail='已识别 12 条')])
        with patch.object(w.process, 'processId', return_value=4321), patch.object(gui.QProcess, 'start') as killer:
            w.stop()
            self.assertEqual(['/PID', '4321', '/T', '/F'], killer.call_args.args[1])
        self.emit(stage='完成', message='过时消息', percent=100)
        w.finished(1, gui.QProcess.CrashExit)
        self.assertEqual('已暂停', w.items()[0].text(1))
        self.assertEqual('已暂停', w.items()[0].child(0).text(1))
        self.assertEqual('20%', w.items()[0].child(0).text(4))
        self.assertEqual(3, len(gui.preferences(self.state)['pending']))
        self.worker.assert_called_once()
        w.begin()
        self.assertIs(w.current, w.items()[0])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        w.clear_queue()
        self.assertEqual([], w.items())
        self.assertTrue((self.root / 'a/比赛.mp4').is_file())

    def test_parallel_progress(self):
        w = self.window
        w.begin()
        steps = [dict(name='提取音频', status='完成', seconds=6.32, percent=100),
                 dict(name='英文识别', status='进行中', seconds=84, percent=50, detail='已识别 280 条'),
                 dict(name='中文翻译', status='进行中', seconds=33, percent=None, detail='等待首批译文')]
        self.emit(stage='处理中', message='识别与翻译并行', percent=25, steps=steps)
        task = w.current
        self.assertTrue(task.isExpanded())
        self.assertEqual('25%', task.text(4))
        self.assertEqual('6.32 秒', task.child(0).text(2))
        self.assertEqual('0:01:24', task.child(1).text(2))
        self.assertEqual('—', task.child(2).text(4))
        self.assertEqual('等待首批译文', task.child(2).text(3))
        task.setExpanded(False)
        for step in steps:
            step.update(status='完成', percent=100)
        self.emit(stage='完成', message='已完成', percent=100, steps=steps)
        w.finished(0, gui.QProcess.NormalExit)
        self.assertFalse(task.isExpanded())
        self.assertEqual('100%', task.child(2).text(4))
        self.assertEqual('已完成', task.text(1))
        self.assertIsNot(task, w.current)
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)

    def test_format_delivery(self):
        w = self.window
        self.assertEqual(('ass', 'standalone'), (w.format.currentData(), w.delivery.currentData()))
        w.toggle.click()
        w.language.setCurrentIndex(w.language.findData('bilingual'))
        w.fields['en_font_size'].setValue(100)
        w.fields['font_size'].setValue(50)
        self.assertTrue(w.panel.isVisible())
        with patch.object(gui.QMessageBox, 'warning') as warning:
            w.begin()
            warning.assert_called_once()
            self.worker.assert_not_called()
        w.format.setCurrentIndex(w.format.findData('srt'))
        w.delivery.setCurrentIndex(w.delivery.findData('mkv'))
        self.assertTrue(w.panel.isHidden())
        self.assertTrue(w.toggle.isHidden())
        self.assertIn('不重新编码', w.mode_hint.text())
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('srt', args[args.index('--format') + 1])
        self.assertEqual('mkv', args[args.index('--delivery') + 1])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = gui.SubtitleWindow(self.state)
        self.addCleanup(restored.deleteLater)
        self.assertEqual(('srt', 'mkv'), (restored.format.currentData(), restored.delivery.currentData()))


if __name__ == '__main__':
    unittest.main()
