"""Round-trip a synthetic sample with FFmpeg and FFprobe."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pysubs2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from subtitle_paths import FF, PROBE
from subtitle_mux import _probe, _track, _verify, mux


def packets(path, selector):
    data = subprocess.check_output([
        PROBE, "-v", "error", "-select_streams", selector,
        "-show_packets", "-show_entries", "packet=data_hash,pts_time",
        "-show_data_hash", "sha256", "-of", "json", path])
    return json.loads(data)["packets"]


class MuxTest(unittest.TestCase):
    def test_worker_publishes_verified_mkv_and_reuses_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            shutil.copytree(ROOT / 'app', root / 'app', ignore=shutil.ignore_patterns('__pycache__'))
            video = root / 'clip.mp4'
            subprocess.run([FF, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x90',
                            '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo',
                            '-t', '3', '-c:v', 'mpeg4', '-c:a', 'aac', video], check=True)
            video.with_suffix('.en.srt').write_text('1\n00:00:00,100 --> 00:00:01,700\nHello.\n', 'utf8')
            cmd = [sys.executable, root / 'app/fast_subtitles.py', video, '--output', root,
                   '--format', 'srt', '--delivery', 'mkv']
            env = dict(os.environ, SUBMINT_MEDIA_ROOT=str(root), PYVIDEOTRANS_HOME='',
                       PATH=os.pathsep.join([str(FF.parent), str(PROBE.parent), os.environ['PATH']]))
            for stage in ('完成', '已跳过'):
                log = subprocess.check_output(cmd, env=env, encoding='utf8', timeout=30)
                event = json.loads(log.splitlines()[-1])
                self.assertEqual(event['stage'], stage)
                self.assertEqual(Path(event['output']), root / 'clip.en.srt.mkv')
            result = root / 'clip.en.srt.mkv'
            self.assertEqual(len(list(root.glob('*.mkv'))), 1)
            self.assertFalse(list(root.glob('.subtitle-*')))
            subtitles = subprocess.check_output([FF, '-v', 'error', '-i', result, '-map', '0:s:0',
                                                 '-c', 'copy', '-f', 'srt', 'pipe:1'])
            cue, = pysubs2.SSAFile.from_string(subtitles.decode('utf-8-sig'), format_='srt')
            self.assertEqual((cue.start, cue.end, cue.plaintext), (100, 1700, 'Hello.'))

    def test_language_aliases_and_unlisted_targets(self):
        self.assertEqual(_track(("source", "fre"), "en"), ("Original + French", "fra"))
        self.assertEqual(_track(("source", "jw"), "en"), ("Original + Javanese", "jav"))
        self.assertEqual(_track(("source", "yue"), "en"), ("Original + Cantonese", "yue"))
        self.assertEqual(_track(("source", "fil"), "en"), ("Original + FIL", "fil"))
        self.assertEqual(_track(("source", "eo"), "en"), ("Original + EO", "epo"))
        self.assertEqual(_track(("en", "zh"), "fr"), ("English + 简体中文", "eng"))
        self.assertEqual(_track(("zh", "source"), "en"), ("中文与原文", "zho"))
        self.assertEqual(_track(("fr", "source"), "en"), ("French + Original", "fra"))
        for invalid in ("auto", "zz", "", "invalid"):
            with self.assertRaises(ValueError):
                _track(("source", invalid), "ja")

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            video = p / "source.mp4"
            subprocess.run([FF, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90",
                            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "8",
                            "-c:v", "mpeg4", "-c:a", "aac", "-timecode", "00:00:00:00",
                            video], check=True)
            srt, ass = p / "字幕 1.srt", p / "字幕 2.ass"
            rows = pysubs2.SSAFile()
            rows.append(pysubs2.SSAEvent(start=1000, end=2210, text="第一圈"))
            rows.append(pysubs2.SSAEvent(start=3000, end=5000, text="进站"))
            rows.save(str(srt))
            meta = p / "chapters.txt"
            meta.write_text(";FFMETADATA1\ntitle=Race\n[CHAPTER]\nTIMEBASE=1/1000\n"
                            "START=0\nEND=8000\ntitle=Lap 1\n", encoding="utf8")
            multi = p / "two tracks.mkv"
            subprocess.run([FF, "-v", "error", "-i", video, "-i", srt, "-i", meta,
                            "-map", "0:v", "-map", "0:a", "-map", "0:a", "-map", "1:s",
                            "-map_metadata", "2", "-map_chapters", "2", "-c", "copy",
                            "-metadata:s:a:1", "language=fra", "-disposition:a:1", "0",
                            "-avoid_negative_ts", "disabled", multi], check=True)
            lines = {"source": ("一周目", "ピットイン"), "zh": ("第一圈", "进站"),
                     "en": ("Lap one", "Pit stop"), "fr": ("Premier tour", "Arrêt au stand")}
            for src, subtitle, fields, tracks, title, code in (
                    (video, srt, ("zh",), 1, "简体中文", "zho"),
                    (video, srt, ("en",), 1, "English", "eng"),
                    (video, srt, ("source", "en"), 1, "Original + English", "eng"),
                    (video, srt, ("source", "fr"), 1, "Original + French", "fra"),
                    (multi, ass, ("zh", "en"), 2, "简体中文 + English", "zho"),
                    (multi, ass, ("source", "zh"), 2, "原文与中文", "zho")):
                for index, row in enumerate(rows):
                    row.text = r"\N".join(lines[field][index] for field in fields)
                rows.save(str(subtitle))
                dest = p / ('-'.join(fields) + ".mkv")
                updates = []
                mux(src, subtitle, dest, fields, updates.append, source_language="ja")
                tags = _probe(dest)["streams"][-1]["tags"]
                self.assertEqual((tags["title"], tags["language"]), (title, code))
                self.assertEqual(updates, sorted(updates))
                self.assertEqual((updates[0], updates[-1]), (0, 1))
                for selector in ["v:0"] + [f"a:{i}" for i in range(tracks)]:
                    before, after = packets(src, selector), packets(dest, selector)
                    self.assertEqual(len(before), len(after))
                    for a, b in zip(before, after):
                        self.assertEqual(a["data_hash"], b["data_hash"])
                        self.assertAlmostEqual(float(a["pts_time"]), float(b["pts_time"]), delta=.000501)
                fmt = subtitle.suffix[1:]
                text = subprocess.check_output([FF, "-v", "error", "-copyts", "-i", dest, "-map", "0:s:0",
                                                "-c", "copy", "-f", fmt, "pipe:1"])
                got = pysubs2.SSAFile.from_string(text.decode("utf-8-sig"), format_=fmt)
                self.assertEqual([(r.start, r.end, r.text) for r in rows],
                                 [(r.start, r.end, r.text) for r in got])
                with self.assertRaises(FileExistsError):
                    mux(src, subtitle, dest, fields, updates.append)
            result = _probe(dest)
            self.assertEqual(result["format"]["tags"]["title"], "Race")
            self.assertEqual(result["chapters"][0]["tags"]["title"], "Lap 1")
            self.assertEqual(len(result["streams"]), 4)
            result["streams"][0]["width"] += 1
            with self.assertRaisesRegex(ValueError, "width"):
                _verify(_probe(multi), result, "ass", "zho", "原文与中文", 5)
            for code, expected in (("auto", "und"), ("en", "eng"), ("ja", "jpn"), ("ko", "kor"),
                                   ("fr", "fra"), ("de", "deu"), ("es", "spa"), ("zh", "zho"),
                                   ("jw", "jav"), ("haw", "haw"), ("yue", "yue")):
                with self.subTest(source=code):
                    out = p / ("original-" + code + ".mkv")
                    mux(video, srt, out, ("source",), updates.append, source_language=code)
                    tags = _probe(out)["streams"][-1]["tags"]
                    self.assertEqual(tags.get("language", "und"), expected)
                    self.assertEqual(tags["title"], "Original")


if __name__ == "__main__":
    unittest.main()
