"""Round-trip a synthetic sample with FFmpeg and FFprobe."""
import json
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
    def test_language_aliases_and_unlisted_targets(self):
        self.assertEqual(_track("bilingual-fre","en"), ("Original + French", "fra"))
        self.assertEqual(_track("bilingual-jw","en"), ("Original + Javanese", "jav"))
        self.assertEqual(_track("bilingual-yue","en"), ("Original + Cantonese", "yue"))
        self.assertEqual(_track("bilingual-fil","en"), ("Original + FIL", "fil"))
        self.assertEqual(_track("bilingual-eo","en"), ("Original + EO", "epo"))
        for invalid in ("bilingual-auto", "bilingual-zz", "bilingual-", "invalid"):
            with self.assertRaises(ValueError):
                _track(invalid,"ja")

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
            for src, subtitle, lang, tracks, title, code in (
                    (video, srt, "zh", 1, "简体中文", "zho"),
                    (video, srt, "bilingual-en", 1, "Original + English", "eng"),
                    (video, srt, "bilingual-fr", 1, "Original + French", "fra"),
                    (multi, ass, "bilingual", 2, "原文与中文", "zho")):
                if lang.startswith("bilingual"):
                    translations = {"zho": ("第一圈", "进站"), "eng": ("Lap one", "Pit stop"),
                                    "fra": ("Premier tour", "Arrêt au stand")}[code]
                    for row, source, translation in zip(rows, ("一周目", "ピットイン"), translations):
                        row.text = source + r"\N" + translation
                    rows.save(str(subtitle))
                dest = p / (lang + ".mkv")
                updates = []
                mux(src, subtitle, dest, lang, updates.append, source_language="ja")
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
                    mux(src, subtitle, dest, lang, updates.append)
            result = _probe(dest)
            self.assertEqual(result["format"]["tags"]["title"], "Race")
            self.assertEqual(result["chapters"][0]["tags"]["title"], "Lap 1")
            self.assertEqual(len(result["streams"]), 4)
            result["streams"][0]["width"] += 1
            with self.assertRaisesRegex(ValueError, "width"):
                _verify(_probe(multi), result, "ass", "zho", 5)
            for code, expected in (("auto", "und"), ("en", "eng"), ("ja", "jpn"), ("ko", "kor"),
                                   ("fr", "fra"), ("de", "deu"), ("es", "spa"), ("zh", "zho"),
                                   ("jw", "jav"), ("haw", "haw"), ("yue", "yue")):
                with self.subTest(source=code):
                    out = p / ("original-" + code + ".mkv")
                    mux(video, srt, out, "en", updates.append, source_language=code)
                    tags = _probe(out)["streams"][-1]["tags"]
                    self.assertEqual(tags.get("language", "und"), expected)
                    self.assertEqual(tags["title"], "Original")


if __name__ == "__main__":
    unittest.main()
