"""One setup page for first launch, settings and incomplete jobs."""
import sys
import sysconfig
from pathlib import Path

from PySide6.QtCore import Qt, QProcess
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QMessageBox, QVBoxLayout

from desktop_ui import PathLabel, button, label, row
from download_model import MODELS, download_folder
from subtitle_library import ggml_model, validate_model
from subtitle_paths import LOCAL_FFMPEG, tool


def valid_model(path):
    try:
        return validate_model(path) if path else None
    except (OSError, ValueError):
        return None


def _step(layout, number, title, description):
    frame = QFrame()
    frame.setObjectName('setupRow')
    grid = QGridLayout(frame)
    grid.setContentsMargins(16, 14, 16, 14)
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(7)
    grid.setColumnStretch(1, 1)
    badge = label(str(number), 'step')
    badge.setFixedSize(26, 26)
    badge.setAlignment(Qt.AlignCenter)
    grid.addWidget(badge, 0, 0)
    grid.addWidget(label(title, 'sectionTitle'), 0, 1)
    grid.addWidget(label(description, 'hint'), 1, 1, 1, 2)
    layout.addWidget(frame)
    return grid


class SetupDialog(QDialog):
    def __init__(self, w, *, task=False, speech=True):
        super().__init__(w)
        self.owner = w
        self.task = task
        self.try_cache = False
        self.speech = speech
        self.deps = w.dependencies
        t = w.t
        self.setWindowTitle('SubMintAI')
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMinimumWidth(620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        layout.addWidget(label(t('生成前准备', 'Prepare this batch') if task else
                               t('快速配置', 'Quick setup'), 'pageTitle'))
        if not speech:
            layout.addWidget(label(t('读取内挂字幕或封装 MKV 需要 FFmpeg 和 ffprobe。',
                                     'Embedded subtitles and MKV output require FFmpeg and ffprobe.'), 'hint'))
        elif not task:
            layout.addWidget(label(t('已有外挂原文？可跳过配置，直接导出字幕文件。',
                                     'Have a sidecar file? Skip setup to export subtitles.'), 'hint'))

        self.windows = sysconfig.get_platform() == 'win-amd64'
        self.media = _step(layout, 1, t('媒体工具', 'Media tools'),
                           t('FFmpeg 和 ffprobe · 提取音轨和内挂字幕、封装 MKV',
                             'FFmpeg and ffprobe · Extract audio and subtitles or create MKV'))
        self.media_status = label('', 'ready')
        self.media.addWidget(self.media_status, 0, 2, Qt.AlignRight)
        self.media_path = PathLabel()
        self.media.addWidget(self.media_path, 2, 1, 1, 2)
        self.install = button(t('下载安装 · 119 MB', 'Install · 119 MB'), w.download_ffmpeg)
        self.install.setToolTip(t('下载并校验应用专用版本，需 400 MB 空间。', 'Install a verified local copy. Allow 400 MB.'))
        self.media.addWidget(self.install, 3, 1, Qt.AlignLeft)
        manual = ('brew install ffmpeg' if sys.platform == 'darwin' else
                  t('用系统包管理器安装，例如 apt install ffmpeg',
                    'Use your package manager, e.g. apt install ffmpeg'))
        self.manual = label(manual, 'hint')
        self.manual.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.media.addWidget(self.manual, 3, 1)
        self.recheck = button(t('重新检测', 'Recheck'), self.deps.scan)
        self.media.addWidget(self.recheck, 3, 2)

        if speech:
            self.models = _step(layout, 2, t('本机识别模型', 'Local speech model'),
                                t('Whisper · 在本机将语音转成字幕', 'Whisper · Transcribe audio on this device'))
            self.model_status = label('', 'ready')
            self.models.addWidget(self.model_status, 0, 2, Qt.AlignRight)
            self.model_path = PathLabel()
            self.models.addWidget(self.model_path, 2, 1, 1, 2)
            self.models_box = QComboBox()
            self.models_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.models_box.setAccessibleName(t('识别模型', 'Speech model'))
            self.models.addWidget(self.models_box, 3, 1)
            self.download = button('', self.fetch)
            self.download.setToolTip(t('从 Hugging Face 下载并校验', 'Download from Hugging Face and verify'))
            self.models.addWidget(self.download, 3, 1, Qt.AlignLeft)
            self.browse = button(t('选择本地模型…', 'Choose local model…'), self.choose)
            self.models.addWidget(self.browse, 3, 2)
            self.engine = button(t('配置 whisper.cpp', 'Set up whisper.cpp'), self.deps.details)
            self.models.addWidget(self.engine, 4, 2)
            self.fallback = button('', self.fetch)
            self.models.addWidget(self.fallback, 4, 1, Qt.AlignLeft)
            self.fallback_path = PathLabel()
            self.models.addWidget(self.fallback_path, 5, 1, 1, 2)
            folders = [w.model.currentData(), *(w.model.itemData(i) for i in range(w.model.count())),
                       *(str(download_folder(name)) for name in MODELS)]
            for folder in dict.fromkeys(folders):
                if folder and Path(folder).is_dir() and (model := valid_model(folder)):
                    self.models_box.addItem(model.name, str(model))
            self.models_box.currentIndexChanged.connect(self.refresh)

        self.destination = PathLabel('hint')
        self.destination.set_path(t('保存到  ·  ', 'Save to  ·  ') +
                                  (w.output.text().strip() or t('视频所在目录', 'Beside each video')))
        layout.addWidget(self.destination)
        self.skip = button(t('返回', 'Back') if task else t('稍后设置', 'Skip for now'), self.reject)
        self.skip.setObjectName('quiet')
        self.skip.setDefault(True)
        self.cache = button(t('尝试使用缓存', 'Try cache'), self.use)
        self.done_button = button(t('使用并生成', 'Use and start') if task else
                                  t('使用并完成', 'Use and finish'), self.use)
        self.done_button.setObjectName('start')
        row(layout, self.skip, None, self.cache, self.done_button)
        self.skip.setFocus()
        self.deps.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        t = self.owner.t
        checking = self.deps.worker.state() != QProcess.NotRunning
        missing = self.deps.media_missing()
        self.media_status.setText(t('检测中…', 'Checking…') if checking else
                                  t('需安装', 'Setup needed') if missing else t('已就绪', 'Ready'))
        self.recheck.setEnabled(not checking)
        self.install.setVisible(self.windows and missing and not checking)
        self.manual.setVisible(not self.windows and missing and not checking)
        if missing:
            location = str(LOCAL_FFMPEG) if self.windows else t('加入 PATH 后重启应用', 'Restart after changing PATH')
        else:
            location = '  ·  '.join(dict.fromkeys(str(tool(name).parent) for name in ('ffmpeg', 'ffprobe')))
        self.media_path.set_path(t('正在查找工具…', 'Locating tools…') if checking else location)
        ready = not missing
        can_cache = not self.deps.results.get('ffprobe') and self.owner.delivery.currentData() != 'mkv'
        if self.speech:
            self.recommended = ('ggml-small' if self.deps.results.get('whisper_cpp') == ''
                                and set(self.deps.gpus) & {'apple', 'amd'} else 'small')
            path = self.models_box.currentData()
            cpp_missing = bool(path and ggml_model(path) and self.deps.results.get('whisper_cpp'))
            self.model_status.setText(t('缺少引擎', 'Engine missing') if cpp_missing else
                                      t('已就绪', 'Ready') if path else t('推荐', 'Recommended'))
            self.model_path.set_path(str(path or download_folder(self.recommended)))
            self.models_box.setVisible(bool(path))
            self.download.setVisible(not path)
            self.download.setText(t('下载 ', 'Download ') + self.recommended)
            local = self.models_box.findData(str(download_folder('small'))) >= 0
            self.fallback.setText(t('改用 small', 'Use small') if local else t('下载 small', 'Download small'))
            self.fallback_path.set_path('Hugging Face → ' + str(download_folder('small')))
            self.fallback_path.setVisible(cpp_missing and not local)
            self.engine.setVisible(cpp_missing)
            self.fallback.setVisible(cpp_missing)
            ready = ready and bool(path) and not cpp_missing
            can_cache = bool(path) and self.owner.delivery.currentData() != 'mkv'
        self.cache.setVisible(self.task and not checking and not ready and can_cache)
        self.done_button.setEnabled(ready and not checking)
        self.adjustSize()

    def select(self, path):
        if not valid_model(path):
            QMessageBox.warning(self, self.owner.t('模型不可用', 'Invalid model'),
                                self.owner.t('请选择完整的 Whisper 模型目录。', 'Choose a complete Whisper model folder.'))
            return
        index = self.models_box.findData(str(path))
        if index < 0:
            index = self.models_box.count()
            self.models_box.addItem(Path(path).name, str(path))
        self.models_box.setCurrentIndex(index)
        self.refresh()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, self.owner.t(
            '选择 CTranslate2 或 GGML 模型目录', 'Choose a CTranslate2 or GGML model folder'))
        if path:
            self.select(path)

    def fetch(self):
        path = download_folder(self.recommended)
        if self.models_box.findData(str(path)) < 0:
            path = self.owner.fetch_model(self.recommended)
        if path:
            self.select(path)

    def use(self):
        if self.speech:
            path = self.models_box.currentData()
            if not path or not self.owner.add_resource(self.owner.model, Path(path)):
                self.models_box.removeItem(self.models_box.currentIndex())
                self.refresh()
                return
        self.try_cache = self.sender() is self.cache
        self.accept()
