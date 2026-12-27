"""Render, verify and publish a sidecar or a stream-copied MKV."""
import os
import sys
import tempfile
from pathlib import Path

import pysubs2

from subtitle_job import POSITIONS


def save_srt(rows, path, fields):
    subs = pysubs2.SSAFile()
    for row in rows:
        event = pysubs2.SSAEvent(start=round(row['start']*1000), end=round(row['end']*1000))
        event.plaintext = '\n'.join(row[field] for field in fields)
        subs.append(event)
    subs.save(str(path), encoding='utf8')


def style_ass(args, rows, out, fields):
    subs = pysubs2.SSAFile()
    subs.info.update(PlayResX='1920', PlayResY='1080', WrapStyle='0', ScaledBorderAndShadow='yes')
    main = pysubs2.SSAStyle(fontname=args.font, fontsize=args.font_size, outline=2, shadow=1,
                            alignment=pysubs2.Alignment(POSITIONS[args.position]),
                            marginl=60, marginr=60, marginv=args.margin)
    subs.styles = {'Default': main}
    if len(fields) == 2:
        subs.styles['Secondary'] = main.copy()
        subs.styles['Secondary'].fontname = args.en_font
        subs.styles['Secondary'].fontsize = args.en_font_size
    escape = str.maketrans({chr(92):'＼','{':'｛','}':'｝'})
    for row in rows:
        text = r'\N{\rSecondary}'.join(row[field].translate(escape) for field in fields)
        subs.append(pysubs2.SSAEvent(start=round(row['start']*1000), end=round(row['end']*1000), text=text))
    subs.save(str(out), encoding='utf8')


def publish(video, args, rows, clock, note):
    clock.update('导出校验', detail=args.format.upper())
    fields = tuple(args.languages.split(','))
    if fields[0] == 'source':
        original = 'orig' if args.source_language in ('auto', 'zh') else args.source_language
        tag = original if len(fields) == 1 else f'{fields[1]}-{original}'
    elif 'source' in fields:
        tag = '-'.join(fields)
    else:
        # A bare language tag (especially .en.srt) would be matched as a source on the next run.
        tag = 'translated-' + '-'.join(fields)
    mkv = args.delivery == 'mkv'
    ext = f'{tag}.{args.format}' + ('.mkv' if mkv else '')
    with tempfile.TemporaryDirectory(dir=args.output, prefix='.subtitle-') as folder:
        tmp = Path(folder) / ('result.' + ext)
        sub = tmp.with_suffix('') if mkv else tmp
        if args.format == 'ass':
            style_ass(args, rows, sub, fields)
        else:
            save_srt(rows, sub, fields)
        check = pysubs2.load(str(sub), encoding='utf8')
        if len(check) != len(rows) or any(s.end <= s.start or not s.plaintext.strip() for s in check):
            raise ValueError('成品校验失败')
        if mkv:
            from subtitle_mux import mux
            clock.finish('导出校验', f'{note}{len(rows)} 条')
            clock.update('封装 MKV', 0, '复制原画和音轨')
            mux(video, sub, tmp, fields, lambda r: clock.update(
                '封装 MKV', min(99, int(100*r)), f'原画和音轨 · {r:.1%}'), source_language=args.source_language)
        for i in range(10000):
            suffix = '' if not i else f'.{i}'
            out = args.output / f'{video.stem}{suffix}.{ext}'
            if out.exists():
                if (not mkv and out.is_file() and out.stat().st_size == tmp.stat().st_size
                        and out.read_bytes() == tmp.read_bytes()):
                    break
                continue
            try:
                if sys.platform == 'win32':
                    tmp.rename(out)
                else:
                    # POSIX rename overwrites concurrent exports. Link the completed file exclusively.
                    os.link(tmp, out)
                break
            except FileExistsError:
                continue
        else:
            raise FileExistsError('同名文件过多')
    clock.finish('封装 MKV' if mkv else '导出校验', f'{note}{len(rows)} 条 · {out.name}')
    return out
