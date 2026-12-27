import os
import io
import json
from contextlib import redirect_stdout
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import subtitle_gui as gui
import fast_subtitles as pipeline
import dependency_ui
import runtime_install
from dependency_ui import CHECKS, QDialog, QMessageBox, TOOLS


class DependencyGates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.QApplication.instance() or gui.QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.video = self.root/'video.mp4'
        self.video.touch()
        self.w = gui.SubtitleWindow(self.root/'state.json')
        self.addCleanup(self.w.deleteLater)
        self.w.add([self.video])
        platform = patch.object(dependency_ui, 'sys', platform='win32')
        self.platform = platform.start()
        self.addCleanup(platform.stop)
        build = patch('sysconfig.get_platform', return_value='win-amd64')
        self.build = build.start()
        self.addCleanup(build.stop)

    def test_posix_setup_guidance_and_cpu_fallback(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        for platform, text in [('darwin', 'brew install ffmpeg'), ('linux', 'package manager')]:
            self.platform.platform = platform
            self.build.return_value = platform
            w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(ffmpeg='missing', cuda='runtime'))
            with patch.object(QDialog, 'exec', return_value=QDialog.Rejected):
                w.dependencies.details()
            grid = w.findChildren(QDialog)[-1].layout()
            self.assertIn(text, grid.itemAtPosition(len(TOOLS), 0).widget().text())
            self.assertIsNone(grid.itemAtPosition(len(TOOLS) + 1, 0))
            self.assertIsNone(grid.itemAtPosition(len(TOOLS) + 1, 1))
            self.assertEqual(w.process.processEnvironment().value('SUBMINT_CPU_ONLY'), '1')
            if platform == 'darwin':
                self.assertEqual(grid.itemAtPosition(1, 1).widget().text(), 'CPU')
                self.assertEqual(w.dependencies.text(), 'Dependencies · 1 unavailable')

    def test_only_selected_cli_counts_but_details_list_all(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(claude='missing', gemini='missing', deepseek='missing'))
        self.assertEqual(w.dependencies.text(), 'Dependencies')
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('deepseek'))
        self.assertEqual(w.dependencies.text(), 'Dependencies')
        w.language.choices['zh'].trigger()
        self.assertEqual(w.dependencies.text(), 'Dependencies · 1 unavailable')
        with patch.object(QDialog, 'exec', return_value=QDialog.Rejected):
            w.dependencies.details()
        layout = next(d.layout() for d in w.findChildren(QDialog) if d.windowTitle() == 'Dependencies and setup')
        labels = [layout.itemAtPosition(i, 0).widget().text() for i in range(len(TOOLS))]
        self.assertCountEqual(labels, ['FFmpeg + ffprobe', 'CUDA', 'whisper.cpp', 'Codex CLI', 'Claude Code',
                                       'Gemini CLI', 'Cursor CLI', 'OpenCode', 'DeepSeek Harness (selected)'])
        self.assertEqual(layout.itemAtPosition(3, 1).widget().text(), 'Command found')
        self.assertIn('quota', layout.itemAtPosition(3, 1).widget().toolTip())
        w.language.choices['zh'].trigger()
        self.assertEqual(w.dependencies.text(), 'Dependencies')

    def test_scan_notifies_setup_on_start_and_finish(self):
        deps = self.w.dependencies
        changes = []
        deps.changed.connect(lambda: changes.append(deps.media_missing()))
        result = dict.fromkeys(CHECKS, '') | dict(ffprobe='missing')
        with patch.object(deps.worker, 'start'), \
                patch.object(deps.worker, 'readAllStandardOutput', return_value=json.dumps(result).encode()):
            deps.scan()
            deps.finished(0)
        self.assertEqual(changes, [False, True])

    def test_whisper_cpp_build_requires_confirmation_and_supported_platform(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))

        def open_dialog(dialog):
            grid = dialog.layout()
            column = grid.itemAtPosition(2, 2).widget()
            self.assertIn('actual GPU backend', grid.itemAtPosition(2, 1).widget().toolTip())
            if target:
                self.assertEqual(column.text(), 'Build for ' + target)
                self.assertEqual(column.isEnabled(), w.current is None)
                column.click()
            else:
                self.assertIsInstance(column, gui.QLabel)
            return dialog.result()

        with patch.object(QDialog, 'exec', open_dialog), patch.object(w, 'install_whisper_cpp') as install, \
                patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes) as prompt:
            for system, arch, target in [('win32', 'AMD64', 'Vulkan'), ('linux', 'x86_64', 'Vulkan'),
                                         ('darwin', 'arm64', 'Metal'), ('darwin', 'x86_64', None)]:
                self.platform.platform = system
                self.build.return_value = 'win-amd64' if system == 'win32' else system
                w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(whisper_cpp='missing'))
                with patch('platform.machine', return_value=arch):
                    w.dependencies.details()
            self.assertEqual(install.call_count, 3)
            target = 'Metal'
            with patch('platform.machine', return_value='arm64'):
                prompt.return_value = QMessageBox.No
                w.dependencies.details()
                w.current = w.items()[0]
                w.dependencies.details()
            self.assertEqual(prompt.call_count, 4)
            self.assertEqual(install.call_count, 3)

    def test_gpu_detection_recommends_models_without_downloading(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        cases = [
            ('win32', ['nvidia'], '', 'small', None),
            ('win32', ['nvidia', 'amd'], 'runtime', 'small', 'Vulkan'),
            ('win32', ['amd'], 'runtime', 'ggml-small', 'Vulkan'),
            ('linux', ['amd'], 'no_gpu', 'ggml-small', 'Vulkan'),
            ('darwin', ['apple'], 'no_gpu', 'ggml-small', 'Metal'),
            ('win32', [], 'runtime', None, 'Vulkan'),
        ]
        with patch.object(w, 'run_download') as download:
            for system, gpus, cuda, model, build in cases:
                self.platform.platform = system
                self.build.return_value = 'win-amd64' if system == 'win32' else system
                results = dict.fromkeys(CHECKS, '') | dict(cuda=cuda, whisper_cpp='missing', gpus=gpus)
                with patch.object(w.dependencies.worker, 'readAllStandardOutput', return_value=json.dumps(results).encode()):
                    w.dependencies.finished(0)
                self.assertEqual(w.model.placeholderText(), f'Try {model}' if model else 'No model selected')
                self.assertEqual('Recommended' in w.model_groups[False].text(), 'nvidia' in gpus)
                self.assertEqual('Recommended' in w.model_groups[True].text(), bool({'amd', 'apple'} & set(gpus)))
                with patch('platform.machine', return_value='arm64' if system == 'darwin' else 'x86_64'), \
                        patch.object(QDialog, 'exec', return_value=QDialog.Rejected):
                    w.dependencies.details()
                grid = w.findChildren(QDialog)[-1].layout()
                notes = grid.itemAtPosition(len(TOOLS), 0).widget().text()
                if build:
                    self.assertIn(build, grid.itemAtPosition(2, 2).widget().text())
                    requirements = grid.itemAtPosition(2, 2).widget().toolTip()
                    self.assertIn('CMake', requirements)
                    self.assertIn('glslc' if build == 'Vulkan' else 'Xcode', requirements)
                    self.assertNotIn('CMake', notes)
                if gpus and 'nvidia' not in gpus:
                    self.assertNotIn('CUDA', notes)
                self.assertEqual(w.dependencies.text(), 'Dependencies')
                offer_cuda = grid.itemAtPosition(len(TOOLS) + 1, 1)
                self.assertEqual(offer_cuda is not None, system == 'win32' and cuda == 'runtime'
                                 and (not gpus or 'nvidia' in gpus))
                self.assertIsNone(w.model.currentData())
            download.assert_not_called()

    def test_whisper_cpp_installer_takes_no_arguments_and_rechecks(self):
        w = self.w
        (self.root / 'install_whisper_cpp.py').write_text(
            "import sys; print('{\"percent\":60}', flush=True); sys.exit(int(len(sys.argv)!=1))", encoding='utf8')
        with patch.object(gui, 'APP', self.root), patch.object(w.dependencies, 'scan') as scan, \
                patch.object(QMessageBox, 'warning') as warning:
            w.install_whisper_cpp()
            warning.assert_not_called()
            scan.assert_called_once_with()

    @patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='0'))
    def test_ggml_selection_does_not_depend_on_cuda(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        model = self.root / 'custom'
        model.mkdir()
        (model / 'ggml-small.bin').write_bytes(b'lmggmock')
        for system in ('darwin', 'linux', 'win32'):
            self.platform.platform = system
            w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(cuda='no_gpu'))
            self.assertEqual(w.process.processEnvironment().value('SUBMINT_CPU_ONLY'), '1')
            w.add_resource(w.model, model)
            self.assertEqual(w.dependencies.text(), 'Dependencies')
            self.assertFalse(w.process.processEnvironment().contains('SUBMINT_CPU_ONLY'))
            self.assertEqual(w.options()['model_dir'], str(model))
            w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(whisper_cpp='missing'))
            self.assertEqual(w.dependencies.text(), 'Dependencies · 1 unavailable')
            with patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='1')):
                w.dependencies.model_changed()
                self.assertEqual(w.process.processEnvironment().value('SUBMINT_CPU_ONLY'), '1')
            w.model.setCurrentIndex(-1)
            self.assertEqual(w.dependencies.text(), 'Dependencies')

    def test_ffmpeg_checks_both_commands_but_offers_one_install(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        deps = w.dependencies
        mkv = w.delivery.model().item(w.delivery.findData('mkv'))

        def click_install(dialog):
            grid = dialog.layout()
            action = grid.itemAtPosition(len(TOOLS) + 1, 0)
            if not deps.media_missing():
                self.assertIsNone(action)
            else:
                self.assertIn('FFmpeg', action.widget().text())
                self.assertEqual(action.widget().isEnabled(), w.current is None)
                action.widget().click()
            return dialog.result()

        with patch.object(QDialog, 'exec', click_install), patch.object(w, 'download_ffmpeg') as download:
            for ffmpeg, ffprobe in [('missing', ''), ('', 'missing'), ('missing', 'missing'),
                                    ('broken', ''), ('', 'broken'), ('', '')]:
                results = dict.fromkeys(CHECKS, '') | dict(ffmpeg=ffmpeg, ffprobe=ffprobe)
                with patch.object(deps.worker, 'readAllStandardOutput', return_value=json.dumps(results).encode()):
                    deps.finished(0)
                self.assertEqual(deps.results, results)
                self.assertTrue(mkv.isEnabled())
                self.assertEqual(deps.text(), 'Dependencies · 1 unavailable' if ffmpeg or ffprobe else 'Dependencies')
                deps.details()
            self.assertEqual(download.call_count, 5)
            w.current = w.items()[0]
            deps.apply(dict.fromkeys(CHECKS, '') | dict(ffprobe='broken', cuda='runtime'))
            deps.details()
            self.assertEqual(download.call_count, 5)

    def test_ffmpeg_repair_and_rollback(self):
        w = self.w
        w.dependencies.results = {'ffmpeg': '', 'ffprobe': 'broken'}
        dest = self.root / 'ffmpeg'
        dest.mkdir()
        (dest / 'previous').touch()

        def stage(label, script, work, progress):
            self.assertEqual(script, 'download_ffmpeg.py')
            folder = Path(work)/'ffmpeg'
            folder.mkdir()
            (folder/'ffmpeg.exe').touch()
            (folder/'ffprobe.exe').touch()
            return 1

        with patch.object(runtime_install, 'LOCAL_FFMPEG', dest), patch.object(w.dependencies, 'scan') as scan, \
                patch.object(w, 'run_download') as download, patch.object(QMessageBox, 'warning') as warning, \
                patch('shutil.disk_usage') as usage:
            usage.return_value.free = 500_000_000
            download.return_value = 0
            w.download_ffmpeg()
            warning.assert_not_called()
            download.return_value = 1  # Missing staged directory must leave the original intact.
            w.download_ffmpeg()
            self.assertTrue((dest/'previous').is_file())
            warning.assert_called_once()
            scan.assert_not_called()
            download.side_effect = stage
            w.download_ffmpeg()
            self.assertEqual({p.name for p in dest.iterdir()}, {'ffmpeg.exe', 'ffprobe.exe'})
            self.assertEqual(len(list(self.root.glob('ffmpeg-backup-*/previous'))), 1)
            scan.assert_called_once()

    def test_incomplete_media_check_requires_repair(self):
        deps = self.w.dependencies
        for key in ('ffmpeg', 'ffprobe'):
            incomplete = dict.fromkeys(CHECKS - {key}, '')
            for data in (incomplete, incomplete | {key: None}):
                with patch.object(deps.worker, 'readAllStandardOutput', return_value=json.dumps(data).encode()):
                    deps.finished(0)
                self.assertTrue(deps.media_missing())

    @patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='0'))
    def test_mkv_opens_media_setup_and_gpu_recovers_after_recheck(self):
        w = self.w
        self.video.with_suffix('.en.srt').touch()
        i = w.delivery.findData('mkv')
        w.delivery.setCurrentIndex(i)
        w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(ffmpeg='missing', cuda='runtime', codex='missing'))
        self.assertTrue(w.delivery.model().item(i).isEnabled())
        self.assertTrue(w.start.isEnabled())
        self.assertEqual(w.process.processEnvironment().value('SUBMINT_CPU_ONLY'), '1')
        with patch.object(w.process, 'start') as worker:
            w.start.click()
            self.assertIsNotNone(w.guide)
            self.assertFalse(w.guide.speech)
            self.assertTrue(w.guide.install.isVisible())
            self.assertFalse(w.guide.done_button.isEnabled())
            w.dependencies.apply(dict.fromkeys(CHECKS, ''))
            self.assertTrue(w.guide.done_button.isEnabled())
            w.guide.reject()
            worker.assert_not_called()
        self.assertEqual(w.delivery.currentData(), 'mkv')
        self.assertFalse(w.process.processEnvironment().contains('SUBMINT_CPU_ONLY'))

    def test_gpu_download_requires_missing_runtime_and_consent(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))

        def click_download(dialog):
            grid = dialog.layout()
            action = grid.itemAtPosition(len(TOOLS) + 1, 1)
            reason = w.dependencies.results['cuda']
            if reason != 'runtime':
                self.assertIsNone(action)
                if reason == '':
                    self.assertEqual('Ready', grid.itemAtPosition(1, 1).widget().text())
            else:
                self.assertEqual(action.widget().isEnabled(), w.current is None)
                action.widget().click()
            return dialog.result()

        def confirm(box):
            self.assertIs(box.defaultButton(), box.button(QMessageBox.No))
            for word in ('PyPI', '1.13 GB', '3 GB', '.submint/cuda-runtime'):
                self.assertIn(word, box.text())
            self.assertEqual(box.informativeText().count('https://pypi.org/project/'), 3)
            return decision

        with patch.object(QDialog, 'exec', click_download), patch.object(QMessageBox, 'exec', confirm), \
                patch.object(w, 'download_cuda') as download:
            decision = QMessageBox.Yes
            for reason in ('', 'no_gpu', 'broken', 'runtime'):
                w.dependencies.apply(dict.fromkeys(CHECKS, '') | dict(cuda=reason))
                w.current = w.items()[0] if reason == 'runtime' else None
                w.dependencies.details()
            w.current = None
            decision = QMessageBox.No
            w.dependencies.details()
            download.assert_not_called()
            w.ui_language.setCurrentIndex(w.ui_language.findData('zh'))
            decision = QMessageBox.Yes
            w.dependencies.details()
            download.assert_called_once_with()

    def test_gpu_staging_and_recheck(self):
        w = self.w
        w.dependencies.results['cuda'] = 'runtime'
        dest = self.root/'.submint/cuda-runtime'
        script = self.root/'download_cuda.py'
        script.write_text("import sys; sys.exit(1)", encoding='utf8')
        with patch.object(gui, 'APP', self.root), patch.multiple(runtime_install, CUDA_DIR=dest, LOCAL_CUDA=dest), \
                patch.object(w.dependencies, 'scan') as scan, patch.object(QMessageBox, 'warning') as warning, \
                patch('shutil.disk_usage') as usage:
            usage.return_value.free = 4_000_000_000
            with patch.object(w, 'run_download', return_value=0):
                w.download_cuda()
                self.assertEqual(list(dest.parent.iterdir()), [])
                warning.assert_not_called()
                scan.assert_not_called()
            w.download_cuda()
            self.assertFalse(dest.exists())
            scan.assert_not_called()
            warning.assert_called_once()
            script.write_text("""import sys, json
from pathlib import Path
folder = Path(sys.argv[1])/'cuda-runtime'
folder.mkdir()
print(json.dumps({'percent': 75}), flush=True)
(folder/'test.dll').write_bytes(b'mock')
""", encoding='utf8')
            w.download_cuda()
            scan.assert_called_once()
            self.assertEqual((dest/'test.dll').read_bytes(), b'mock')
            with patch.object(w, 'run_download') as worker:
                w.download_cuda()
                worker.assert_not_called()
            self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_sidecar_needs_no_external_tool_and_mkv_fails_before_translation(self):
        self.video.with_suffix('.en.srt').write_text('1\n00:00:00,000 --> 00:00:01,500\nHello\n', encoding='utf8')
        args = pipeline.parser().parse_args([str(self.video), '--output', str(self.root), '--language','en'])
        with patch.object(pipeline,'CACHE',self.root/'jobs'), patch.object(pipeline,'check',return_value='missing') as check, \
                patch('subtitle_translation.request_lines',side_effect=AssertionError), redirect_stdout(io.StringIO()):
            pipeline.run(args)
            check.assert_not_called()
            self.assertTrue(list(self.root.glob('*.ass')))
            args.delivery = 'mkv'
            args.language = 'zh'
            with self.assertRaisesRegex(RuntimeError, '请安装或修复 FFmpeg，然后重新检测环境'):
                pipeline.run(args)
            self.assertFalse(list(self.root.glob('*.mkv')))

    def test_extraction_blocked_before_asr(self):
        args = pipeline.parser().parse_args([str(self.video),'--output',str(self.root),'--language','en'])
        with patch.object(pipeline,'CACHE',self.root/'jobs'), patch.object(pipeline,'check',return_value='broken'), \
                patch.object(pipeline,'validate_model',return_value=self.root), patch.object(pipeline,'transcribe',side_effect=AssertionError):
            args.model_dir = self.root
            with self.assertRaisesRegex(RuntimeError, '请安装或修复 FFmpeg，然后重新检测环境'):
                pipeline.run(args)


if __name__ == '__main__':
    unittest.main()
