"""Offline queue checks. The mock worker never invokes ASR or translation."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import subtitle_gui as gui
import download_model


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / 'queue.json'
        patch.object(gui, 'MODEL', None).start()
        patch.object(gui, 'system_language', return_value='zh').start()
        self.addCleanup(patch.stopall)
        self.window = self.create_window()
        self.window.show()
        self.app.processEvents()
        for filename in ['a/比赛.mp4', 'b/比赛.MKV', 'c.ts', 'other.txt']:
            path = self.root / filename
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.window.add([self.root, self.root / 'a/比赛.mp4'])
        self.worker = patch.object(self.window.process, 'start').start()

    def create_window(self):
        window = gui.SubtitleWindow(self.state)
        self.addCleanup(window.deleteLater)
        # Deferred Qt deletion can outlive a test and fire a real CLI catalog query.
        self.addCleanup(window.model_delay.stop)
        return window

    def emit(self, **data):
        payload = (json.dumps(data, ensure_ascii=False) + '\n').encode()
        with patch.object(self.window.process, 'readAllStandardOutput', side_effect=[payload[:12], payload[12:]]):
            self.window.read()
            self.window.read()

    def test_dynamic_models_preserve_edits_and_ignore_late_results(self):
        w = self.window
        w.language.choices['zh'].trigger()
        self.assertFalse(w.model_delay.isActive())
        w.more.click()
        self.assertTrue(w.model_delay.isActive())
        w.model_delay.stop()
        query = Mock()
        query.readAllStandardOutput.return_value = b'{"models":["codex-one","codex-two"],"source":"cli"}'
        w.model_queries['codex'] = query
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('claude'))
        w.model_delay.stop()
        w.ai_model.setEditText('custom')
        w.models_ready('codex', query, 0)
        self.assertEqual('custom', w.ai_model.currentText())
        self.assertEqual(-1, w.ai_model.findText('codex-one'))
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('codex'))
        self.assertEqual(['codex-one', 'codex-two'], [w.ai_model.itemText(i) for i in range(w.ai_model.count())])
        self.assertEqual('', w.ai_model.currentText())
        w.ai_model.setEditText('my-choice')
        for code in (0, 1):
            w.model_queries['codex'] = query
            w.models_ready('codex', query, code)
            self.assertEqual('my-choice', w.ai_model.currentText())
            self.assertEqual(2, w.ai_model.count())
        self.assertEqual('cache', w.model_lists['codex'][1])
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('deepseek'))
        self.assertFalse(w.model_delay.isActive())
        self.assertTrue(w.model_refresh.isHidden())

    def test_model_worker_and_refresh(self):
        w = self.window
        script = self.root/'provider_models.py'
        script.write_text('import json,sys; print(json.dumps(dict(models=[sys.argv[1]+"-new"],source="cli")))')
        with patch.object(gui, 'APP', self.root):
            w.language.choices['zh'].trigger()
            w.model_refresh.click()
            self.assertFalse(w.model_refresh.isEnabled())
            self.assertTrue(w.model_queries['codex'].waitForFinished(5000))
            self.assertTrue(w.model_refresh.isEnabled())
            self.assertEqual('codex-new', w.ai_model.itemText(0))
            self.assertEqual('', w.ai_model.currentText())
            self.assertNotIn('ai_model', w.options())

    def test_translation_settings(self):
        w = self.window
        self.assertTrue(w.ai_settings.isHidden())
        w.language.choices['zh'].trigger()
        self.assertFalse(w.ai_settings.isVisible())
        w.more.click()
        w.model_delay.stop()
        self.assertTrue(w.ai_settings.isVisible())
        self.assertEqual(6, w.ai_cli.count())
        self.assertEqual('codex', w.ai_cli.currentData())
        self.assertNotIn('ai_model', w.options())
        w.ai_model.setEditText('my-model')
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('claude'))
        self.assertEqual('', w.ai_model.currentText())
        w.ai_model.setEditText('sonnet')
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('deepseek'))
        self.assertFalse(w.ai_model.isEnabled())
        self.assertNotIn('ai_model', w.options())
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('claude'))
        self.assertEqual('sonnet', w.ai_model.currentText())
        w.advanced.accept()
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('claude', args[args.index('--ai-cli') + 1])
        self.assertEqual('sonnet', args[args.index('--ai-model') + 1])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = self.create_window()
        self.assertEqual('sonnet', restored.options()['ai_model'])
        restored.ai_cli.setCurrentIndex(restored.ai_cli.findData('codex'))
        self.assertEqual('my-model', restored.ai_model.currentText())
        restored.ai_model.clearEditText()
        self.assertNotIn('ai_model', restored.options())

    def test_select_one_or_two_with_mouse_keyboard_and_restore(self):
        from PySide6.QtTest import QTest
        w = self.window
        picker = w.language
        menu = picker.menu()
        actions = picker.choices
        self.assertEqual([a.text() for a in actions.values()], ['原文', '中文', '英文'])
        self.assertFalse(actions['source'].isEnabled())
        QTest.mouseClick(picker, gui.Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(menu.isVisible())
        QTest.mouseClick(menu, gui.Qt.LeftButton, pos=menu.actionGeometry(actions['zh']).center())
        self.assertTrue(menu.isVisible())
        self.assertEqual(w.options()['languages'], 'source,zh')
        self.assertFalse(actions['en'].isEnabled())
        QTest.mouseClick(menu, gui.Qt.LeftButton, pos=menu.actionGeometry(actions['en']).center())
        self.assertEqual(picker.selected, ('source', 'zh'))
        menu.setActiveAction(actions['source'])
        QTest.keyClick(menu, gui.Qt.Key_Space)
        self.assertEqual(picker.text(), '中文')
        self.assertEqual(w.options()['languages'], 'zh')
        self.assertFalse(w.ai_settings.isHidden())
        self.assertTrue(w.secondary[0].isHidden())
        self.assertFalse(actions['zh'].isEnabled())
        QTest.keyClick(menu, gui.Qt.Key_Escape)
        # A second window can restore the pending queue before the first starts or exits.
        restored = self.create_window()
        self.assertEqual(restored.language.selected, ('zh',))
        self.assertEqual(len(restored.items()), len(w.items()))
        with patch.object(restored.process, 'start') as worker:
            restored.begin()
        args = worker.call_args.args[1]
        self.assertEqual(args[args.index('--languages') + 1], 'zh')
        self.assertNotIn('--language', args)
        restored.stop()
        restored.finished(1, gui.QProcess.CrashExit)

    def test_gui_to_worker_chinese_only_and_chinese_english(self):
        import shutil
        import pysubs2
        shutil.copytree(gui.APP, self.root / 'app', ignore=shutil.ignore_patterns('__pycache__'))
        video = self.root / 'c.ts'
        video.with_suffix('.en.srt').write_text('1\n00:00:01,000 --> 00:00:03,000\nGood morning.\n', 'utf8')
        glossary = self.root / 'words.json'
        glossary.write_text(json.dumps(dict(name='Greeting', language='zh', phrases={'Good morning.': '早上好。'})), 'utf8')
        w = gui.SubtitleWindow(self.root / 'isolated.json')
        self.addCleanup(w.deleteLater)
        env = w.process.processEnvironment()
        env.insert('PATH', str(self.root))
        w.process.setProcessEnvironment(env)
        w.add_resource(w.scene, glossary)
        w.language.choices['zh'].trigger()
        w.language.choices['source'].trigger()
        with patch.object(gui, 'APP', self.root / 'app'):
            for dual, expected in [(False, '早上好。'), (True, '早上好。\nGood morning.')]:
                if dual:
                    w.language.choices['en'].trigger()
                for fmt in ('ass', 'srt'):
                    w.clear_queue()
                    w.format.setCurrentIndex(w.format.findData(fmt))
                    w.add([video])
                    w.start.click()
                    self.assertTrue(w.process.waitForFinished(10000))
                    task = w.items()[0]
                    self.assertTrue(task.data(1, gui.ROLE), task.text(3))
                    cues = pysubs2.load(task.data(3, gui.ROLE), encoding='utf8')
                    self.assertEqual([(cue.start, cue.end, cue.plaintext) for cue in cues], [(1000, 3000, expected)])

    def test_two_translations_follow_list_order_and_same_language_is_reused(self):
        w = self.window
        for code in ('en', 'source', 'zh'):
            w.language.choices[code].trigger()
        self.assertEqual(w.options()['languages'], 'zh,en')
        self.assertEqual(w.language.text(), '中文 + 英文')
        self.assertFalse(w.secondary[0].isHidden())
        self.assertEqual(w.targets, {'zh', 'en'})
        w.source_language.setCurrentIndex(w.source_language.findData('en'))
        self.assertEqual(w.targets, {'zh'})
        w.language.choices['zh'].trigger()
        self.assertFalse(w.targets)
        self.assertTrue(w.ai_settings.isHidden())
        w.language.choices['source'].trigger()
        self.assertTrue(w.secondary[0].isHidden())
        self.assertEqual(w.options()['languages'], 'source,en')
        w.source_language.setCurrentIndex(0)
        self.assertEqual(w.targets, {'en'})
        self.assertFalse(w.secondary[0].isHidden())

    def test_glossary_targets_queue_and_language_switch(self):
        w = self.window
        for filename, language in [('first', 'fr'), ('second', 'fra'), ('third', 'ja'), ('fourth', 'en')]:
            library = self.root / (filename + '.json')
            library.write_text(json.dumps(dict(name=filename, language=language)))
            w.add_resource(w.scene, library)
        self.assertEqual(list(w.language.choices), ['source', 'zh', 'en', 'fr', 'ja'])
        self.assertEqual(('source',), w.language.selected)
        w.language.choices['fr'].trigger()
        self.assertEqual('原文 + 法语', w.language.text())
        self.assertFalse(w.ai_settings.isVisible())
        w.more.click()
        w.model_delay.stop()
        self.assertTrue(w.ai_settings.isVisible())
        self.assertFalse(w.secondary[0].isHidden())
        self.assertIn('目标语言不同', w.scene.toolTip())
        w.scene.setCurrentIndex(1)
        self.assertEqual('法语 · first', w.scene.currentText())
        self.assertEqual(str(self.root / 'first.json'), w.scene.toolTip())
        w.ai_model.setEditText('my-model')
        w.advanced.accept()
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('source,fr', args[args.index('--languages') + 1])
        self.assertEqual('my-model', args[args.index('--ai-model') + 1])
        self.assertEqual(str(self.root / 'first.json'), args[args.index('--library') + 1])
        self.emit(stage='语音识别 + Translation · FR',
                  steps=[dict(name='Translation · FR', status='进行中', seconds=4)])
        self.assertIn('法语', w.current.child(0).text(0))
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        self.assertEqual('Source + French', w.language.text())
        self.assertEqual('French · first', w.scene.currentText())
        self.assertEqual('Translate to French', w.current.child(0).text(0))
        self.assertEqual('Transcribe + Translate to French', w.current.toolTip(1))
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = self.create_window()
        self.assertEqual(w.options(), restored.options())
        restored.source_language.setCurrentIndex(restored.source_language.findData('fr'))
        self.assertFalse(restored.targets)
        self.assertEqual(('source', 'fr'), restored.language.selected)
        restored.source_language.setCurrentIndex(restored.source_language.findData('ar'))
        self.assertEqual({'fr'}, restored.targets)
        self.assertEqual('Arabic', restored.source_language.currentText())

    def test_reimport_updates_glossary_target_and_rejects_invalid_language(self):
        w = self.window
        path = self.root / 'glossary.json'
        path.write_text('{"name":"Custom","language":"haw"}')
        w.add_resource(w.scene, path)
        w.language.choices['haw'].trigger()
        self.assertEqual('原文 + Hawaiian', w.language.text())
        path.write_text('{"name":"Custom","language":"de"}')
        w.add_resource(w.scene, path)
        self.assertNotIn('haw', w.language.choices)
        self.assertIn('de', w.language.choices)
        self.assertEqual(('source',), w.language.selected)
        self.assertTrue(w.ai_settings.isHidden())
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        path.write_text('{"name":"Custom","language":"bad-code"}')
        with patch.object(gui.QMessageBox, 'warning') as warning:
            w.add_resource(w.scene, path)
            self.assertIn('Invalid language code', warning.call_args.args[2])
        self.assertIn('target language', w.message('terms 需要原文到目标语言的单行文本映射，最长 300 个字符'))

    def test_auto_same_language(self):
        w = self.window
        w.language.choices['en'].trigger()
        w.begin()
        steps = [dict(name=name, status='等待中') for name in ['语音识别', '英文翻译', '自动校对', '导出校验']]
        self.emit(stage='语音识别', steps=steps)
        self.emit(stage='完成', message='原文与译文语言相同，仅导出原文 · 3 条', output='video.orig.ass',
                  steps=[dict(name=name, status='完成') for name in ['语音识别', '导出校验']])
        w.finished(0, gui.QProcess.NormalExit)
        self.assertEqual(2, w.items()[0].childCount())
        self.assertIn('仅导出原文', w.items()[0].text(3))
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        self.assertIn('source only', w.items()[0].text(3))
        self.assertEqual(('source', 'en'), w.language.selected)
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)

    def test_install_cli_and_skill(self):
        w = self.window
        button = w.cli_install
        self.assertFalse(button.isVisible())
        w.settings_button.click()
        self.assertTrue(button.isVisible())
        self.assertEqual(button.text(), '安装 CLI + Skill')
        with patch.object(w.cli_worker, 'start') as start, \
             patch.object(w.cli_worker, 'readAllStandardOutput') as output, \
             patch.object(gui.QMessageBox, 'information') as info, patch.object(gui.QMessageBox, 'warning') as warn:
            button.click()
            self.assertEqual(start.call_args.args[1][-5:], ['skill','install','--with-cli','--agent','codex'])
            self.assertFalse(button.isEnabled())
            output.return_value = b'{"path":"SKILL.md","cli":"submint"}'
            w.cli_finished(0)
            self.assertIn('submint --version', info.call_args.args[2])
            self.assertTrue(button.isEnabled())
            w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
            self.assertEqual(button.text(), 'Install CLI + Skill')
            button.menu().actions()[1].trigger()
            self.assertEqual(start.call_args.args[1][-1], 'claude')
            output.return_value = b'{"error":"conflict"}'
            w.cli_finished(1)
            self.assertEqual(warn.call_args.args[2], 'conflict')
            self.assertTrue(button.isEnabled())
        self.worker.assert_not_called()

    def test_language_switch(self):
        w = self.window
        self.assertEqual('auto', w.ui_language.currentData())
        self.assertEqual(0, w.model.count())
        self.assertNotIn('model_dir', w.options())
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        self.assertEqual('Start', w.start.text())
        self.assertEqual('Pending', w.items()[0].text(1))
        self.assertEqual('Source', w.language.text())
        w.language.choices['en'].trigger()
        self.assertFalse(w.secondary[0].isHidden())
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('source,en', args[args.index('--languages') + 1])
        self.assertNotIn('--ui-language', args)
        self.emit(stage='英文翻译', message='已译 2 / 3 条', percent=60,
                  steps=[dict(name='英文翻译', status='进行中', seconds=3)])
        self.assertEqual('Translate to English', w.current.child(0).text(0))
        w.ui_language.setCurrentIndex(w.ui_language.findData('zh'))
        self.assertEqual('进行中', w.current.child(0).text(1))
        self.assertEqual('已译 2 / 3 条', w.current.text(3))
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        self.emit(stage='失败', message='没有英文译文')
        w.finished(1, gui.QProcess.NormalExit)
        self.assertEqual('Failed', w.items()[0].text(1))
        self.assertEqual('No English translation returned.', w.items()[0].text(3))
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = self.create_window()
        self.assertEqual('Resume', restored.start.text())
        self.assertEqual('Source + English', restored.language.text())
        with patch.object(gui, 'system_language', return_value='en'):
            restored.ui_language.setCurrentIndex(0)
            self.assertEqual('System', restored.ui_language.currentText())
        restored.ui_language.setCurrentIndex(restored.ui_language.findData('zh'))
        self.assertEqual('原文 + 英文', restored.language.text())

    def test_download_selected_model(self):
        w = self.window
        with patch.object(download_model, 'ROOT', self.root):
            with self.assertRaises(ValueError):
                download_model.download_folder('../other')
            folder = download_model.download_folder('small')
            folder.mkdir(parents=True)
            (folder/'model.bin').write_bytes(b'mock')
            for file in ('config.json', 'tokenizer.json'):
                (folder/file).write_text('{}', encoding='utf8')
            script = self.root/'download_model.py'
            script.write_text('import sys; sys.exit(0 if sys.argv[1] == "small" else 1)', encoding='utf8')
            with patch.object(gui, 'APP', self.root), patch.object(gui.QMessageBox, 'warning') as warning:
                menu = w.model_download.menu()
                action = next(a for a in menu.actions() if a.text() == 'small')
                action.trigger()
                warning.assert_not_called()
                self.assertEqual(str(folder), w.options()['model_dir'])
                w.download_model('medium')
                warning.assert_called_once()
                self.assertEqual([str(folder)], gui.preferences(self.state)['models'])

    def test_ggml_menu_and_errors_follow_interface_language(self):
        w = self.window
        w.dependencies.apply(dict(gpus=['amd'], cuda='no_gpu', whisper_cpp='missing'))
        self.assertIn('推荐', w.model_groups[True].text())
        self.assertIn('环境检测', w.message('whisper-cli not found'))
        self.assertIn('退出码 3', w.message('whisper-cli failed (exit 3)'))
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        self.assertIn('Recommended for AMD Vulkan', w.model_groups[True].text())
        self.assertIn('whisper.cpp', w.model_download.toolTip())
        with patch.object(w, 'download_model') as download:
            next(a for a in w.model_download.menu().actions() if a.text() == 'ggml-small').trigger()
            download.assert_called_once_with('ggml-small')

    def test_first_video_setup_and_existing_subtitles(self):
        w = self.window
        w.clear_queue()
        self.assertTrue(w.empty.isVisible())
        self.assertTrue(w.queue.isVisible() and w.queue.header().isVisible())
        self.assertFalse(w.queue_tools.isEnabled() or w.bar.isVisible())
        self.assertFalse(w.start.isEnabled())
        video = self.root / 'c.ts'
        with patch.object(gui.QFileDialog, 'getOpenFileNames', return_value=([str(video)], '')):
            w.pick_video.click()
        self.assertTrue(w.queue.isVisible() and w.queue_tools.isVisible())
        self.assertFalse(w.empty.isVisible())
        with patch.object(download_model, 'ROOT', self.root):
            w.start.click()
            self.assertTrue(w.guide.isVisible())
            self.worker.assert_not_called()
            w.guide.skip.click()
            video.with_suffix('.en.srt').touch()
            w.start.click()
            self.assertIsNone(w.guide)
        self.worker.assert_called_once()
        self.assertTrue(w.pause.isVisible() and w.bar.isVisible())
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        self.assertFalse(w.pause.isVisible() or w.bar.isVisible())

    def test_translation_setup_only_when_relevant(self):
        w = self.window
        w.dependencies.apply({'codex': 'missing', 'claude': '', 'cuda': 'missing'})
        self.assertFalse(w.setup_action.isVisible())
        w.language.choices['zh'].trigger()
        self.assertTrue(w.setup_action.isVisible())
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('claude'))
        self.assertFalse(w.setup_action.isVisible())

    def test_queue(self):
        w = self.window
        self.assertEqual(3, len(w.items()))
        self.assertEqual('SubMintAI', w.windowTitle())
        self.assertNotIn('library', w.options())
        self.assertEqual('auto', w.options()['source_language'])
        self.assertEqual('source', w.options()['languages'])
        self.assertTrue(w.secondary[0].isHidden())
        w.language.choices['zh'].trigger()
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
        restored = self.create_window()
        self.assertEqual(1, len(restored.items()))
        self.assertEqual(english, restored.items()[0].data(2, gui.ROLE))
        w.begin()
        self.emit(stage='完成', message='成功', percent=100, output='字幕.ass')
        w.finished(0, gui.QProcess.NormalExit)
        self.assertFalse(w.start.isEnabled())
        self.assertEqual([], gui.preferences(self.state)['pending'])

    def test_source_language_and_scene(self):
        w = self.window
        self.assertIn('.orig', w.source_language.toolTip())
        self.assertEqual(['auto', *gui.LANGUAGES],
                         [w.source_language.itemData(i) for i in range(w.source_language.count())])
        self.assertGreaterEqual(w.source_language.findData('ar'), 0)
        self.assertGreaterEqual(w.source_language.findData('yue'), 0)
        self.assertEqual(1, w.scene.count())
        self.assertEqual('auto', w.source_language.currentData())
        w.source_language.setCurrentIndex(w.source_language.findData('ja'))
        self.assertIn('.ja', w.source_language.toolTip())
        self.assertNotIn('.en', w.source_language.toolTip())
        self.assertEqual('原文', w.language.text())
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertNotIn('--scene', args)
        self.assertEqual('ja', args[args.index('--source-language') + 1])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = self.create_window()
        self.assertEqual(w.options(), restored.options())

    def test_folder_filters_generated_mkv(self):
        generated = [self.root / ('race' + suffix) for suffix in
                     ('.JA.SRT.MKV', '.orig.ass.mkv', '.fr-IT.ass.mkv', '.en-orig.srt.mkv', '.yue-haw.srt.mkv')]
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
            self.assertEqual(2, w.scene.count())
            self.assertEqual('中文 · Workshop', w.scene.currentText())
            self.assertEqual('my-whisper', w.model.currentText())
            self.assertEqual([str(library)], gui.preferences(self.state)['libraries'])
            self.assertEqual([str(model)], gui.preferences(self.state)['models'])
            w.begin()
            args = self.worker.call_args.args[1]
            self.assertEqual(str(model), args[args.index('--model-dir') + 1])
            self.assertNotIn('--scene', args)
            self.assertEqual(str(library), args[args.index('--library') + 1])
            w.stop()
            w.finished(1, gui.QProcess.CrashExit)
            restored = self.create_window()
            self.assertEqual(w.options(), restored.options())
            self.assertEqual(1, restored.model.count())
            restored.model.setCurrentIndex(-1)
            restored.scene.setCurrentIndex(0)
            self.assertNotIn('model_dir', restored.options())
            self.assertNotIn('library', restored.options())
            restored.scene.setCurrentIndex(1)
            self.assertEqual(str(library), restored.options()['library'])
        with patch.object(gui.QMessageBox, 'warning') as warning:
            w.add_resource(w.model, self.root / 'missing-model')
            w.add_resource(w.scene, self.root / 'missing-file.json')
            self.assertEqual(2, warning.call_count)
            self.assertEqual(str(model), w.model.currentData())
            self.assertEqual(str(library), w.scene.currentData())

    def test_missing_output_is_retryable_even_after_normal_exit(self):
        w = self.window
        w.begin()
        self.emit(stage='准备', message='正在处理')
        w.finished(0, gui.QProcess.NormalExit)
        self.assertEqual('失败', w.items()[0].text(1))
        self.assertIn('重试', w.items()[0].text(3))
        self.assertEqual(3, len(gui.preferences(self.state)['pending']))
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)

    def test_pause(self):
        w = self.window
        w.begin()
        self.emit(stage='识别', message='处理中', percent=20,
                  steps=[dict(name='识别', status='进行中', seconds=15, percent=20, detail='已识别 12 条')])
        with patch.object(w.process, 'processId', return_value=4321), patch.object(gui.QProcess, 'start') as killer, \
                patch.object(gui, 'terminate_tree') as terminate:
            w.stop()
            if sys.platform == 'win32':
                self.assertEqual(['/PID', '4321', '/T', '/F'], killer.call_args.args[1])
            else:
                terminate.assert_called_once_with(4321)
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

    def test_posix_workers_start_in_a_new_session(self):
        with patch('process_control.sys', platform='darwin'), patch('PySide6.QtCore.QProcess') as process:
            worker = gui.new_worker(None)
            worker.setUnixProcessParameters.assert_called_once_with(process.UnixProcessFlag.CreateNewSession)

    def test_close_while_starting_stops_posix_group_and_saves_queue(self):
        w = self.window
        w.begin()
        with patch.object(gui, 'sys', platform='linux'), patch.object(gui, 'terminate_tree') as terminate, \
                patch.object(gui.QMessageBox, 'question', return_value=gui.QMessageBox.Yes), \
                patch.object(w.process, 'state', return_value=gui.QProcess.Starting), \
                patch.object(w.process, 'processId', return_value=4321):
            self.assertFalse(w.close())
            terminate.assert_not_called()
            w.process.started.emit()
            terminate.assert_called_once_with(4321)
            w.finished(1, gui.QProcess.CrashExit)
        self.assertTrue(w.isHidden())
        self.assertEqual(3, len(gui.preferences(self.state)['pending']))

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
        self.emit(stage='完成', message='已完成', percent=100, output='done.ass', steps=steps)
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
        w.more.click()
        w.toggle.click()
        w.language.choices['zh'].trigger()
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
        self.assertIn('不重新编码', w.delivery.toolTip())
        w.advanced.accept()
        w.begin()
        args = self.worker.call_args.args[1]
        self.assertEqual('srt', args[args.index('--format') + 1])
        self.assertEqual('mkv', args[args.index('--delivery') + 1])
        w.stop()
        w.finished(1, gui.QProcess.CrashExit)
        restored = self.create_window()
        self.assertEqual(('srt', 'mkv'), (restored.format.currentData(), restored.delivery.currentData()))


if __name__ == '__main__':
    unittest.main()
