"""Offer interactive setup only for pending videos that need speech recognition."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from subtitle_inputs import match_source
from subtitle_library import ggml_model, validate_model
from subtitle_paths import MODEL


def _model(w):
    path = w.model.currentData() or MODEL
    try:
        return validate_model(path) if path else None
    except (OSError, ValueError):
        return None


def _ask(w, message, *actions):
    box = QMessageBox(QMessageBox.Question, w.t('准备语音识别', 'Set up transcription'), message, parent=w)
    buttons = [box.addButton(label, QMessageBox.ActionRole) for label in actions]
    buttons[0].setObjectName('add')
    cancel = box.addButton(w.t('取消', 'Cancel'), QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    clicked = box.clickedButton()
    return buttons.index(clicked) if clicked in buttons else None


def ensure_ready(w, pending) -> bool:
    role = Qt.ItemDataRole.UserRole
    source = w.source_language.currentData()
    for item in pending:
        if item.data(2, role):
            continue
        video = Path(item.data(0, role))
        if video.is_file() and not match_source(video.resolve(), source):
            break
    else:
        return True

    t = w.t
    deps = w.dependencies
    model = _model(w)
    if not model:
        cpp = deps.results.get('whisper_cpp') == '' and any(g in deps.gpus for g in ('amd', 'apple'))
        name = 'ggml-small' if cpp else 'small'
        choice = _ask(w, t('未找到原文字幕。下载或导入一个模型，就能在本机识别视频中的语音。',
                           'Source subtitles are missing. Download or import a model to transcribe speech on this device.'),
                      t(f'下载 {name}（推荐）', f'Download {name} (recommended)'), t('导入模型…', 'Import model…'), t('其他型号', 'Other models'))
        if choice == 0:
            w.download_model(name)
        elif choice == 1:
            w.choose_model()
        else:
            if choice == 2:
                w.more.setChecked(True)
            return False
        model = _model(w)
        if not model:
            return False

    missing = ['FFmpeg'] if deps.media_missing() else []
    if deps.results.get('whisper_cpp') in ('missing', 'broken') and ggml_model(model):
        missing.append('whisper.cpp')
    if missing:
        tools = ', '.join(missing)
        choice = _ask(w, t(f'语音识别需要 {tools}。如果已有识别缓存，可尝试直接继续。',
                           f'Transcription needs {tools}. You can continue if a cached transcript is available.'),
                      t('环境检测与安装', 'Dependencies and setup'), t('尝试使用缓存', 'Try cached results'))
        if choice == 0:
            deps.details()
        return choice == 1
    return True
