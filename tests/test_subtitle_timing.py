import io
import json
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from subtitle_timing import Timeline
from subtitle_translation import translation_step


class TimelineTests(unittest.TestCase):
    def test_pending_heartbeat_cannot_replace_output(self):
        with redirect_stdout(io.StringIO()) as log, Timeline(['导出校验']) as clock:
            clock.finish('导出校验')
            with clock.lock:
                late = threading.Thread(target=clock.send)
                late.start()
                clock.send('完成', output='result.ass')
            late.join()
        event = json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual((event['percent'], event['output']), (100, 'result.ass'))

    def test_failure_is_still_reported_after_stopping_the_heartbeat(self):
        with redirect_stdout(io.StringIO()) as log, self.assertRaisesRegex(ValueError, 'error'):
            with Timeline(['导出校验']) as clock:
                clock.update('导出校验')
                raise ValueError('error')
        event = json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual((event['stage'], event['steps'][0]['status']), ('失败', '失败'))

    def test_all_targets_share_the_same_progress_weights(self):
        for target in ('zh', 'en', 'fr', 'yue'):
            step = translation_step(target)
            clock = Timeline(['提取音频', '语音识别', step, '自动校对', '导出校验'])
            with self.subTest(target=target), redirect_stdout(io.StringIO()) as log:
                clock.finish('提取音频')
                clock.update('语音识别', 50)
                clock.update(step, 20)
                clock.send('完成', output='result.ass')
                percentages = [json.loads(line)['percent'] for line in log.getvalue().splitlines()]
                self.assertEqual(percentages, [4, 25, 35, 100])
