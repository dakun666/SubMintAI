"""Stream-copy picture and original audio, adding one switchable subtitle."""
import json
import subprocess
from pathlib import Path

import pysubs2

from ffmpeg_progress import run_progress
from subtitle_inputs import LANGUAGE_NAMES, iso3, language_code
from subtitle_paths import FF, PROBE

FIELDS = ("codec_type", "codec_name", "extradata_hash", "width", "height", "pix_fmt",
          "color_range", "color_space", "color_transfer", "color_primaries",
          "sample_aspect_ratio", "side_data_list", "channels", "sample_rate")
TRACK_NAMES = dict(LANGUAGE_NAMES, source="Original", zh="简体中文")


def _probe(path):
    return json.loads(subprocess.check_output([
        PROBE, "-v", "error", "-show_streams", "-show_format",
        "-show_chapters", "-show_data_hash", "sha256", "-of", "json", path]))


def _verify(source, result, codec, lang, title, end):
    streams = source["streams"]
    originals = [s for s in streams if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]]
    originals += [s for s in streams if s["codec_type"] == "audio"]
    if len(result["streams"]) != len(originals) + 1:
        raise ValueError("封装后的轨道数量不符")
    if len(source["chapters"]) != len(result["chapters"]):
        raise ValueError("封装后的章节数量不符")
    if abs(float(result["format"]["duration"]) - float(source["format"]["duration"])) > .5:
        raise ValueError("封装后的总时长不符")
    origin = float(source["format"].get("start_time", 0))
    for before, after in zip(originals, result["streams"]):
        for key in FIELDS:
            if before.get(key) != after.get(key):
                raise ValueError(f"原轨道 {before['index']} 的 {key} 未保留")
        for key in ("language", "title"):
            if before.get("tags", {}).get(key, "und") != after.get("tags", {}).get(key, "und"):
                raise ValueError(f"原轨道 {before['index']} 的 {key} 标签未保留")
        if before["disposition"]["default"] != after["disposition"]["default"]:
            raise ValueError(f"原轨道 {before['index']} 默认标志变化")
        if abs(float(before["start_time"]) - origin - float(after["start_time"])) > .001:
            raise ValueError(f"原轨道 {before['index']} 起始时间变化")
    sub = result["streams"][-1]
    if (sub["codec_type"] != "subtitle" or sub["codec_name"] != codec or sub["tags"].get("title") != title
            or sub["tags"].get("language", "und") != lang or not sub["disposition"]["default"]):
        raise ValueError("封装后的字幕格式、语言或默认标志不符")
    h, m, s = sub["tags"]["DURATION"].split(":")
    if abs(int(h) * 3600 + int(m) * 60 + float(s) - end) > .001:
        raise ValueError("封装后的字幕结束时间不符")


def _track(fields, source_language):
    fields = tuple(language_code(f) if f != "source" else f for f in fields)
    if fields == ("source",):
        return "Original", "und" if source_language == "auto" else iso3(source_language)
    if fields == ("source", "zh"):
        return "原文与中文", "zho"
    if fields == ("zh", "source"):
        return "中文与原文", "zho"
    title = " + ".join(TRACK_NAMES.get(code, code.upper()) for code in fields)
    target = next(code for code in fields if code != "source")
    return title, iso3(target)


def mux(video: Path, subtitle: Path, output: Path, fields: tuple[str, ...], progress, source_language="auto"):
    if output.exists():
        raise FileExistsError(output)
    if output.suffix.lower() != ".mkv" or subtitle.suffix.lower() not in (".ass", ".srt"):
        raise ValueError("仅支持将 ASS 或 SRT 字幕封装为 MKV")
    codec = "ass" if subtitle.suffix.lower() == ".ass" else "subrip"
    title, lang = _track(fields, source_language)
    rows = pysubs2.load(str(subtitle), encoding="utf-8-sig").get_text_events()
    if not rows or any(r.start < 0 or r.duration <= 0 or not r.plaintext.strip() for r in rows):
        raise ValueError("字幕为空或时间无效")
    source = _probe(video)
    total = float(source["format"]["duration"])
    # Explicit maps omit MP4 timecode data, cover art and prior subtitles.
    cmd = [FF, "-nostdin", "-hide_banner", "-v", "error", "-n", "-xerror",
           "-abort_on", "empty_output_stream", "-i", video, "-i", subtitle,
           "-map", "0:V", "-map", "0:a", "-map", "1:s:0",
           "-map_metadata", "0", "-map_chapters", "0", "-c", "copy",
           "-metadata:s:s:0", "language=" + lang, "-metadata:s:s:0", "title=" + title,
           "-disposition:s:0", "default", "-avoid_negative_ts", "disabled", output]
    run_progress(cmd, total, lambda _, done, **kw: progress(min(.99, done / total)), "mux", "封装字幕")
    _verify(source, _probe(output), codec, lang, title, max(r.end for r in rows) / 1000)
    progress(1.0)
