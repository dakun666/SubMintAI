import os
import io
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
from dependency_ui import QDialog, TOOLS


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

    def test_only_selected_cli_counts_but_details_list_all(self):
        w = self.w
        w.ui_language.setCurrentIndex(w.ui_language.findData('en'))
        w.dependencies.apply(dict.fromkeys(TOOLS, '') | dict(claude='missing', gemini='missing', deepseek='missing'))
        self.assertEqual(w.dependencies.text(), 'Selected tools ready')
        w.ai_cli.setCurrentIndex(w.ai_cli.findData('deepseek'))
        self.assertEqual(w.dependencies.text(), 'Dependencies · 1 unavailable')
        with patch.object(QDialog, 'exec', return_value=QDialog.Rejected):
            w.dependencies.details()
        layout = w.findChild(QDialog).layout()
        labels = [layout.itemAtPosition(i, 0).widget().text() for i in range(len(TOOLS))]
        self.assertCountEqual(labels, ['FFmpeg', 'ffprobe', 'CUDA', 'Codex CLI', 'Claude Code',
                                       'Gemini CLI', 'Cursor CLI', 'OpenCode', 'DeepSeek Harness (selected)'])

    def test_mkv_and_gpu_are_reenabled_after_recheck(self):
        w = self.w
        i = w.delivery.findData('mkv')
        w.delivery.setCurrentIndex(i)
        w.dependencies.apply(dict.fromkeys(TOOLS, '') | dict(ffmpeg='missing', cuda='runtime', codex='missing'))
        self.assertFalse(w.delivery.model().item(i).isEnabled())
        self.assertFalse(w.start.isEnabled())
        self.assertEqual(w.process.processEnvironment().value('SUBMINT_CPU_ONLY'), '1')
        w.delivery.setCurrentIndex(w.delivery.findData('standalone'))
        self.assertTrue(w.start.isEnabled())
        w.dependencies.apply(dict.fromkeys(TOOLS, ''))
        self.assertTrue(w.delivery.model().item(i).isEnabled())
        self.assertFalse(w.process.processEnvironment().contains('SUBMINT_CPU_ONLY'))

    def test_sidecar_needs_no_external_tool_and_mkv_fails_before_translation(self):
        self.video.with_suffix('.en.srt').write_text('1\n00:00:00,000 --> 00:00:01,500\nHello\n', encoding='utf8')
        args = pipeline.parser().parse_args([str(self.video), '--output', str(self.root), '--language','en'])
        with patch.object(pipeline,'CACHE',self.root/'jobs'), patch.object(pipeline,'check',return_value='missing') as check, \
                patch.object(pipeline,'request_lines',side_effect=AssertionError), redirect_stdout(io.StringIO()):
            pipeline.run(args)
            check.assert_not_called()
            self.assertTrue(list(self.root.glob('*.ass')))
            args.delivery = 'mkv'
            args.language = 'zh'
            with self.assertRaisesRegex(RuntimeError, 'ffmpeg, ffprobe'):
                pipeline.run(args)
            self.assertFalse(list(self.root.glob('*.mkv')))

    def test_extraction_blocked_before_asr(self):
        args = pipeline.parser().parse_args([str(self.video),'--output',str(self.root),'--language','en'])
        with patch.object(pipeline,'CACHE',self.root/'jobs'), patch.object(pipeline,'check',return_value='broken'), \
                patch.object(pipeline,'validate_model',return_value=self.root), patch.object(pipeline,'transcribe',side_effect=AssertionError):
            args.model_dir = self.root
            with self.assertRaisesRegex(RuntimeError, 'ffprobe'):
                pipeline.run(args)


if __name__ == '__main__':
    unittest.main()
