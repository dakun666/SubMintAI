"""Asynchronous stream discovery and per-video source choices for the desktop."""
import os
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import QTreeWidgetItem

from embedded_subtitles import choose, parse_tracks, probe_args
from process_control import new_worker, stop_worker
from subtitle_inputs import LANGUAGE_NAMES, match_source
from subtitle_paths import tool


ROLE = Qt.ItemDataRole.UserRole


class VideoItem(QTreeWidgetItem):
    tracks = ()
    checking = False
    probe_failed = False
    stamp = None

    def __init__(self, path, manual=None):
        super().__init__([path.name, '', '—', ''])
        self.video = path
        self.setData(0, ROLE, str(path))
        self.setData(2, ROLE, manual)
        self.setToolTip(0, str(path))

    @property
    def manual(self):
        return self.data(2, ROLE)

    def source_options(self):
        if self.manual == 'transcribe':
            return {'transcribe': True}
        if type(self.manual) is int:
            return {'subtitle_track': self.manual}
        return {'english': self.manual}

    def source(self, language):
        manual = self.manual
        if manual == 'transcribe':
            return None
        if isinstance(manual, str):
            return Path(manual)
        if manual is None:
            sidecar = match_source(self.video, language)
            if sidecar:
                return sidecar
        try:
            return choose(self.tracks, language, manual)
        except ValueError:
            # Retain a missing explicit index. The worker must reject it instead of substituting ASR.
            return None


class TrackScanner(QObject):
    """Use a single short-lived ffprobe at a time, even after a folder drop."""
    ready = Signal(object)
    idle = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.jobs = deque()
        self.active = None
        self.worker = new_worker(self)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.worker.kill)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(self.error)

    def request(self, item, *, priority=False):
        if item.checking:
            if priority and item is not self.active:
                self.jobs.remove(item)
                self.jobs.appendleft(item)
            return
        try:
            root = os.environ.get('SUBMINT_MEDIA_ROOT')
            if root and not item.video.resolve().is_relative_to(Path(root).resolve()):
                return
            info = item.video.stat()
        except OSError:
            return
        if not info.st_size:
            return
        stamp = (info.st_size, info.st_mtime_ns)
        if item.stamp == stamp and not (priority and item.probe_failed):
            return
        item.stamp = stamp
        item.checking = True
        item.tracks = ()
        item.probe_failed = False
        if priority:
            self.jobs.appendleft(item)
        else:
            self.jobs.append(item)
        if self.active is None:
            self.advance()

    def advance(self):
        if not self.jobs:
            self.idle.emit()
            return
        self.active = self.jobs.popleft()
        self.timeout.start(15000)
        self.worker.start(str(tool('ffprobe')), probe_args(self.active.video))

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.finished(-1)

    def finished(self, code, *_):
        self.timeout.stop()
        raw = bytes(self.worker.readAllStandardOutput())
        self.worker.readAllStandardError()
        item = self.active
        if item is None:
            return
        item.checking = False
        if item.treeWidget():
            if not code:
                try:
                    item.tracks = parse_tracks(raw)
                except RuntimeError:
                    item.probe_failed = True
            else:
                item.probe_failed = True
            self.ready.emit(item)
        self.active = None
        self.advance()

    def discard(self, item):
        if item is self.active:
            self.worker.kill()
        elif item.checking:
            self.jobs.remove(item)

    def shutdown(self):
        self.jobs.clear()
        self.active = None
        self.timeout.stop()
        stop_worker(self.worker)


def track_label(w, track, *, full=False):
    language = w.language_name(track.language) if track.language != 'auto' else w.t('未知语言', 'Unknown')
    parts = [f'#{track.index}  {language}']
    if full:
        name = LANGUAGE_NAMES.get(track.language, language).casefold()
        title = track.title.casefold()
        if title and title not in (language.casefold(), name, name + ' sdh'):
            parts.append(track.title)
        parts.append('SRT' if track.codec == 'subrip' else track.codec.upper())
    if track.sdh and not any('sdh' in part.lower() for part in parts):
        parts.append('SDH')
    if track.forced:
        parts.append(w.t('强制', 'Forced'))
    if full and track.default:
        parts.append(w.t('默认', 'Default'))
    return ' · '.join(parts)


def fill_source_menu(w, item):
    t = w.t
    menu = w.set_source.menu()
    menu.clear()

    def choice(text, value):
        action = menu.addAction(text.replace('&', '&&'))
        action.setCheckable(True)
        action.setChecked(item.manual == value)
        action.triggered.connect(lambda: w.assign_source(item, value))
        return action

    choice(t('自动匹配', 'Automatic'), None)
    external = menu.addAction(t('选择外挂字幕…', 'Choose subtitle file…'), w.choose_english)
    if isinstance(item.manual, str) and item.manual != 'transcribe':
        external.setCheckable(True)
        external.setChecked(True)
    choice(t('使用语音识别', 'Transcribe audio'), 'transcribe')
    menu.addSeparator()
    if item.checking:
        menu.addAction(t('正在检测内挂字幕…', 'Checking embedded subtitles…')).setEnabled(False)
    elif item.probe_failed:
        menu.addAction(t('检测失败，请检查 FFprobe', 'Check ffprobe and try again')).setEnabled(False)
    elif not item.tracks:
        menu.addAction(t('未找到内挂字幕', 'No embedded subtitles')).setEnabled(False)
    else:
        selected = item.source(w.source_language.currentData())
        unsupported = 0
        for track in item.tracks:
            if not track.supported:
                unsupported += 1
                continue
            text = track_label(w, track, full=True)
            if item.manual is None and selected == track:
                text += t(' · 自动选中', ' · Auto-selected')
            choice(text, track.index)
        if unsupported:
            menu.addAction(t(f'{unsupported} 条字幕轨不支持直接读取', f'Unsupported subtitle tracks: {unsupported}')).setEnabled(False)
