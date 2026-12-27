import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from subtitle_messages import chinese_message, english_message


class MessageTests(unittest.TestCase):
    def test_parallel_progress(self):
        self.assertEqual(english_message('语音识别 + 英文翻译'), 'Transcribe + Translate to English')
        self.assertIn('source only', english_message('原文与译文语言相同，仅导出原文'))
        self.assertEqual(english_message('0:00:12 / 0:01:15 · 20 条 · 已译 4 / 20 条 · 复用 2 条'),
                         '0:00:12 / 0:01:15 · Cues: 20 · Translated: 4 / 20 · Reused: 2')

    def test_review_languages(self):
        self.assertEqual(english_message('Proofread · ZH'), 'Proofread Chinese')
        self.assertEqual(chinese_message('Proofread · EN'), '校对 · 英语')

    def test_embedded_subtitles(self):
        self.assertEqual(english_message('提取内挂字幕'), 'Extract embedded subtitles')
        self.assertIn('another track', english_message('指定的内挂字幕轨不存在，请重新选择'))
        self.assertIn('transcribe', english_message('内挂字幕提取失败，请切换字幕轨或使用语音识别'))

    def test_diagnostics(self):
        self.assertEqual(english_message('翻译第 6 条起失败，已保留进度。没有英文译文'),
                         'Translation failed at cue 6. Progress saved. No English translation returned.')
        self.assertIn('model', english_message('请先下载或导入识别模型，或指定原文字幕'))
        self.assertIn('model.bin', english_message('请选择完整的 CTranslate2 Whisper 模型目录，缺少 model.bin'))

    def test_preserve_user_text(self):
        name = '完成 · 失败 + 中文翻译.ass'
        self.assertEqual(english_message(name), name)
        self.assertEqual(english_message('8 条 · ' + name), 'Cues: 8 · ' + name)
        self.assertEqual(english_message(name + ' · 已译 4 / 8 条'), name + ' · Translated: 4 / 8')
        self.assertEqual(english_message('术语库含重复键 完成 · 失败'), 'Duplicate glossary key: 完成 · 失败')
        self.assertEqual(english_message('外部程序失败'), '外部程序失败')
