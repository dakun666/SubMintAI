"""Build the desktop controls. Processing and queue state live outside the layout."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFontComboBox, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QMenu, QLabel, QLineEdit, QProgressBar, QPushButton, QSizePolicy,
    QSpinBox, QToolButton, QTreeWidget, QVBoxLayout, QWidget,
)

from ai_cli import PROVIDERS, model_id
from desktop_theme import stylesheet, icon
from download_model import MODELS
from subtitle_inputs import LANGUAGES
from subtitle_paths import DEFAULT_FONT


class LanguageMenu(QMenu):
    """Toggle choices without closing the popup after the first click."""
    def mouseReleaseEvent(self, event):
        action = self.actionAt(event.position().toPoint())
        if event.button() == Qt.LeftButton and action and action.isCheckable():
            if action.isEnabled():
                action.trigger()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        action = self.activeAction()
        if event.key() == Qt.Key_Space and action and action.isCheckable():
            if action.isEnabled():
                action.trigger()
            return
        super().keyPressEvent(event)


class SubtitlePicker(QPushButton):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName('languages')
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        menu = LanguageMenu(self)
        menu.setObjectName('languageMenu')
        self.setMenu(menu)
        menu.aboutToShow.connect(lambda: menu.setMinimumWidth(self.width()))
        self.choices = {}

    def populate(self, labels, saved, hint):
        menu = self.menu()
        menu.clear()
        menu.addAction(hint).setEnabled(False)
        menu.addSeparator()
        self.choices = {}
        codes = saved.split(',') if isinstance(saved, str) else []
        if not 1 <= len(codes) <= 2 or not all(code in labels for code in codes):
            codes = ['source']
        for code, text in labels.items():
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(code in codes)
            action.triggered.connect(self._toggle)
            self.choices[code] = action
        self._render()

    def _toggle(self):
        self._render()
        self.changed.emit()

    def _render(self):
        self.selected = tuple(code for code, action in self.choices.items() if action.isChecked())
        for action in self.choices.values():
            can_toggle = len(self.selected) > 1 if action.isChecked() else len(self.selected) < 2
            action.setEnabled(can_toggle)
        text = ' + '.join(self.choices[code].text() for code in self.selected)
        self.setText(text)
        self.setToolTip(text)


class PathLabel(QLabel):
    """Keep both ends of long paths visible without widening the window."""
    def __init__(self, name='path'):
        super().__init__()
        self.setObjectName(name)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def set_path(self, text):
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setText(self.fontMetrics().elidedText(text, Qt.ElideMiddle, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_path(self.toolTip())


def button(label, action):
    widget = QPushButton(label)
    widget.clicked.connect(action)
    return widget


def choice(options, saved):
    combo = QComboBox()
    for value, label in options.items():
        combo.addItem(label, value)
    combo.setCurrentIndex(max(0, combo.findData(saved)))
    return combo


def row(layout, *widgets):
    line = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            line.addStretch()
        else:
            line.addWidget(widget)
    layout.addLayout(line)
    return line


def label(text, name):
    widget = QLabel(text)
    widget.setObjectName(name)
    return widget


def build_desktop(w, prefs, model):
    if sys.platform == 'win32' and DEFAULT_FONT not in QFontDatabase.families() and os.environ.get('SystemRoot'):
        QFontDatabase.addApplicationFont(str(Path(os.environ['SystemRoot']) / 'Fonts/msyh.ttc'))
    family = DEFAULT_FONT if DEFAULT_FONT in QFontDatabase.families() else QApplication.font().family()
    w.setFont(QFont(family, 10))
    w.resize(1000, 640)
    w.setAcceptDrops(True)
    w.setObjectName('window')
    w.setStyleSheet(stylesheet())
    layout = QVBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    _settings(w, prefs)
    _toolbar(w, layout)
    main = QHBoxLayout()
    main.setSpacing(0)
    layout.addLayout(main, 1)
    _queue(w, main)
    _choices(w, main, prefs, model, family)
    _status(w, layout)


def _tool(name, caption, action):
    widget = button(caption, action)
    widget.setIcon(icon(name))
    widget.setIconSize(QSize(18, 18))
    return widget


def _toolbar(w, layout):
    line = QFrame()
    line.setObjectName('toolbar')
    bar = QHBoxLayout(line)
    bar.setContentsMargins(10, 6, 10, 6)
    bar.setSpacing(3)
    w.pick_video = _tool('add', '添加视频', w.choose_files)
    w.pick_folder = _tool('folder', '添加文件夹', w.choose_folder)
    bar.addWidget(w.pick_video)
    bar.addWidget(w.pick_folder)
    w.queue_tools = QWidget()
    w.queue_tools.setObjectName('queueTools')
    w.queue_tools.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
    tools = QHBoxLayout(w.queue_tools)
    tools.setContentsMargins(0, 0, 0, 0)
    tools.setSpacing(2)
    w.set_source = QToolButton()
    w.set_source.setText('指定原文字幕…')
    w.set_source.setIcon(icon('source'))
    w.set_source.setIconSize(QSize(18, 18))
    w.set_source.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    w.set_source.setPopupMode(QToolButton.MenuButtonPopup)
    w.set_source.setFocusPolicy(Qt.StrongFocus)
    w.set_source.clicked.connect(w.choose_english)
    sources = QMenu(w.set_source)
    sources.aboutToShow.connect(w.show_sources)
    w.set_source.setMenu(sources)
    w.auto_source = button('恢复自动匹配', w.reset_source)
    w.up = _tool('up', '', lambda: w.move_item(-1))
    w.down = _tool('down', '', lambda: w.move_item(1))
    w.remove = _tool('remove', '', w.remove_selected)
    w.clear = _tool('clear', '', w.clear_queue)
    for widget, caption in ((w.up, '上移'), (w.down, '下移'), (w.remove, '移除所选'), (w.clear, '清空列表')):
        widget.setToolTip(caption)
    for group in ((w.set_source, w.auto_source), (w.up, w.down, w.remove, w.clear)):
        divider = QFrame()
        divider.setFrameShape(QFrame.VLine)
        divider.setFixedHeight(19)
        tools.addSpacing(5)
        tools.addWidget(divider)
        tools.addSpacing(5)
        for widget in group:
            tools.addWidget(widget)
    bar.addWidget(w.queue_tools)
    bar.addStretch()
    bar.addWidget(w.settings_button)
    layout.addWidget(line)


def _status(w, layout):
    footer = QFrame()
    footer.setObjectName('statusbar')
    line = QHBoxLayout(footer)
    line.setContentsMargins(16, 6, 10, 6)
    line.setSpacing(18)
    w.summary = label('', 'hint')
    w.detail = PathLabel('hint')
    w.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
    w.bar = QProgressBar()
    w.bar.setValue(0)
    w.bar.setTextVisible(False)
    w.bar.setFixedWidth(160)
    w.open = _tool('open', '打开输出目录', w.open_output)
    w.open.setObjectName('quiet')
    line.addWidget(w.summary)
    line.addWidget(w.detail, 1)
    line.addWidget(w.bar)
    line.addWidget(w.open)
    layout.addWidget(footer)
    w.output.textChanged.connect(w.refresh)
    w.ai_cli.currentIndexChanged.connect(w.refresh)


def _settings(w, prefs):
    w.ui_language = choice({'auto': '跟随系统', 'zh': '简体中文', 'en': 'English'}, prefs.get('ui_language'))
    w.cli_install = QToolButton()
    w.cli_install.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    w.cli_install.setPopupMode(QToolButton.MenuButtonPopup)
    menu = QMenu(w.cli_install)
    menu.addAction('Codex', lambda: w.install_cli('codex'))
    menu.addAction('Claude Code', lambda: w.install_cli('claude'))
    w.cli_install.setMenu(menu)
    w.cli_install.clicked.connect(lambda: w.install_cli('codex'))
    w.settings = QDialog(w)
    w.settings.setMinimumWidth(360)
    settings = QVBoxLayout(w.settings)
    settings.setContentsMargins(20, 20, 20, 20)
    settings.setSpacing(14)
    row(settings, QLabel('界面语言'), None, w.ui_language)
    w.quick_setup = button('快速配置', w.show_setup)
    settings.addWidget(w.quick_setup)
    settings.addWidget(w.dependencies)
    settings.addWidget(w.cli_install)
    row(settings, None, button('完成', w.settings.accept))
    w.settings_button = _tool('settings', '设置', w.settings.open)
    w.settings_button.setObjectName('quiet')


def _queue(w, layout):
    w.queue = QTreeWidget()
    w.queue.setColumnCount(5)
    w.queue.header().moveSection(4, 3)
    w.queue.header().setStretchLastSection(False)
    w.queue.header().setSectionResizeMode(3, QHeaderView.Stretch)
    w.queue.setColumnWidth(4, 78)
    w.queue.setUniformRowHeights(True)
    w.queue.setAcceptDrops(False)
    w.queue.setSelectionMode(QTreeWidget.ExtendedSelection)
    w.queue.setColumnWidth(0, 215)
    w.queue.setColumnWidth(1, 110)
    w.queue.setColumnWidth(2, 82)
    w.queue.currentItemChanged.connect(w.show_detail)
    w.queue.itemSelectionChanged.connect(w.update_edit_actions)
    canvas = QVBoxLayout(w.queue.viewport())
    w.empty = QFrame()
    w.empty.setObjectName('drop')
    w.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
    empty = QVBoxLayout(w.empty)
    empty.setSpacing(12)
    empty.addStretch()
    mark = QLabel()
    mark.setPixmap(icon('drop').pixmap(38, 38))
    empty.addWidget(mark, 0, Qt.AlignHCenter)
    empty.addWidget(label('拖入视频或文件夹', 'dropTitle'), 0, Qt.AlignHCenter)
    empty.addStretch()
    canvas.addWidget(w.empty)
    layout.addWidget(w.queue, 1)


def _choices(w, layout, prefs, model, family):
    inspector = QFrame()
    inspector.setObjectName('inspector')
    inspector.setFixedWidth(284)
    side = QVBoxLayout(inspector)
    side.setContentsMargins(18, 18, 18, 18)
    side.setSpacing(10)
    side.addWidget(label('输出设置', 'sectionTitle'))
    w.controls = QWidget()
    side.addWidget(w.controls)
    w.advanced = QDialog(w)
    w.advanced.setMinimumWidth(704)
    options = QVBoxLayout(w.advanced)
    options.setContentsMargins(20, 20, 20, 20)
    options.setSpacing(11)
    w.source_language = choice({'auto': '自动识别', **LANGUAGES}, prefs.get('source_language'))
    w.source_language.setMaxVisibleItems(15)
    w.model = QComboBox()
    if model:
        w.add_resource(w.model, model, restoring=True)
    w.scene = choice({'general': '通用'}, 'general')
    for combo, history, selected in [(w.model, 'models', 'model_dir'), (w.scene, 'libraries', 'library')]:
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(15)
        paths = prefs.get(history, [])
        if isinstance(paths, list):
            for name in paths:
                if isinstance(name, str) and Path(name).is_absolute():
                    w.add_resource(combo, Path(name), restoring=True)
        if combo is w.model:
            combo.setCurrentIndex(combo.findData(prefs.get(selected) or (str(model) if model else '')))
        elif prefs.get(selected):
            combo.setCurrentIndex(max(0, combo.findData(prefs[selected])))
        combo.currentIndexChanged.connect(lambda index, box=combo: box.setToolTip(box.itemData(index, Qt.ToolTipRole) or ''))
        combo.setToolTip(combo.currentData(Qt.ToolTipRole) or '')
    w.language = SubtitlePicker()
    w.update_targets(prefs.get('languages'))
    w.format = choice({'ass': 'ASS', 'srt': 'SRT'}, prefs.get('format'))
    w.delivery = choice({'standalone': '外挂字幕文件', 'mkv': '内挂至新 MKV'}, prefs.get('delivery'))
    w.toggle = QPushButton('字幕样式')
    w.toggle.setCheckable(True)
    w.output = QLineEdit()
    w.output.setClearButtonEnabled(True)
    w.output.setAcceptDrops(False)
    if isinstance(prefs.get('directory'), str):
        w.output.setText(prefs['directory'])
    w.more = QPushButton('更多选项')
    w.more.setCheckable(True)
    w.more.setObjectName('more')
    w.more.toggled.connect(w.show_options)
    w.advanced.finished.connect(lambda: w.more.setChecked(False))
    w.advanced.finished.connect(lambda: w.save())
    choices = QVBoxLayout(w.controls)
    choices.setContentsMargins(0, 0, 0, 0)
    choices.setSpacing(6)
    for caption_text, box in [('字幕内容', w.language), ('输出方式', w.delivery),
                              ('字幕格式', w.format), ('保存到', w.output)]:
        caption = label(caption_text, 'hint')
        caption.setBuddy(box)
        choices.addSpacing(4)
        choices.addWidget(caption)
        if box is w.output:
            w.browse = _tool('folder', '', w.choose_output)
            w.browse.setToolTip('选择目录…')
            row(choices, box, w.browse).setStretch(0, 1)
        else:
            choices.addWidget(box)
    choices.addSpacing(9)
    choices.addWidget(w.more)
    side.addStretch()
    w.service_note = label('', 'hint')
    w.service_note.setWordWrap(True)
    side.addWidget(w.service_note)
    w.setup_action = button('', w.setup_tools)
    side.addWidget(w.setup_action)
    w.start = _tool('start', '开始生成', w.start_queue)
    w.start.setObjectName('start')
    w.pause = _tool('pause', '暂停队列', w.stop)
    w.pause.setObjectName('start')
    w.pause.setToolTip('停止当前任务，保留可复用的识别和翻译结果')
    side.addWidget(w.start)
    side.addWidget(w.pause)
    layout.addWidget(inspector)
    _source_options(w, options)
    _translation_options(w, options, prefs)
    _style(w, options, family, prefs)
    w.source_language.currentIndexChanged.connect(w.show_matching)


def _source_options(w, options):
    options.addWidget(label('字幕来源', 'sectionTitle'))
    form = QGridLayout()
    form.setColumnStretch(1, 1)
    form.addWidget(QLabel('源语言'), 0, 0)
    form.addWidget(w.source_language, 0, 1, 1, 3)
    options.addLayout(form)
    import_model = button('导入模型…', w.choose_model)
    import_model.setToolTip('选择 CTranslate2 模型目录或包含一个 ggml-*.bin 的 whisper.cpp 模型目录。只记录路径。')
    import_library = button('导入领域库…', w.choose_library)
    import_library.setToolTip('选择本机领域库 JSON，只保存路径，不复制文件。')
    download = QPushButton('下载模型')
    menu = QMenu(download)
    w.model_groups = {}
    for ggml, backend in ((False, 'faster-whisper · CTranslate2'), (True, 'whisper.cpp · GGML')):
        section = menu.addSection(backend)
        section.setData(backend)
        w.model_groups[ggml] = section
        for name in MODELS:
            if name.startswith('ggml-') == ggml:
                menu.addAction(name, lambda checked=False, size=name: w.download_model(size))
    download.setMenu(menu)
    w.model_download = download
    form.addWidget(QLabel('识别模型'), 1, 0)
    form.addWidget(w.model, 1, 1)
    form.addWidget(download, 1, 2)
    form.addWidget(import_model, 1, 3)
    form.addWidget(QLabel('领域库'), 2, 0)
    form.addWidget(w.scene, 2, 1, 1, 2)
    form.addWidget(import_library, 2, 3)


def _translation_options(w, options, prefs):
    w.ai_cli = choice(PROVIDERS, prefs.get('ai_cli'))
    w.ai_model = QComboBox()
    w.ai_model.setEditable(True)
    w.ai_model.setInsertPolicy(QComboBox.NoInsert)
    w.ai_model.lineEdit().setClearButtonEnabled(True)
    w.ai_model.setMinimumWidth(160)
    w.ai_model.setMaxVisibleItems(12)
    w.ai_models = {}
    saved = prefs.get('ai_models')
    if isinstance(saved, dict):
        for provider in PROVIDERS:
            try:
                w.ai_models[provider] = model_id(saved.get(provider, ''))
            except ValueError:
                continue
    w.ai_cli.currentIndexChanged.connect(w.load_ai_models)
    w.ai_cli.currentIndexChanged.connect(w.dependencies.render)
    w.ai_model.editTextChanged.connect(w.remember_ai_model)
    w.ai_settings = QWidget()
    ai_layout = QHBoxLayout(w.ai_settings)
    ai_layout.setContentsMargins(0, 0, 0, 0)
    w.model_lists = {}
    w.model_queries = {}
    w.model_refresh = button('刷新模型', w.refresh_ai_models)
    w.model_delay = QTimer(w)
    w.model_delay.setSingleShot(True)
    w.model_delay.timeout.connect(w.refresh_ai_models)
    w.ai_model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.load_ai_models()
    for widget in (w.ai_cli, QLabel('AI 模型'), w.ai_model, w.model_refresh):
        ai_layout.addWidget(widget)
    ai_layout.setStretch(2, 1)
    w.ai_label = label('翻译工具', 'sectionTitle')
    options.addWidget(w.ai_label)
    options.addWidget(w.ai_settings)
    w.privacy = label('字幕和上下文可能发送至所选服务并消耗额度。', 'hint')
    options.addWidget(w.privacy)


def _style(w, options, family, prefs):
    w.panel = QWidget()
    grid = QGridLayout(w.panel)
    grid.setColumnStretch(1, 1)
    grid.setContentsMargins(0, 0, 0, 0)
    w.fields = {}
    w.secondary = []
    for i, (name, label, size) in enumerate([('font', '主字体', 48), ('en_font', '第二行字体', 32)]):
        font = QFontComboBox()
        saved_font = prefs.get(name)
        font.setCurrentFont(QFont(saved_font if isinstance(saved_font, str) else family))
        spin = QSpinBox()
        spin.setButtonSymbols(QSpinBox.PlusMinus)
        spin.setRange(1, 300)
        value = prefs.get(name + '_size')
        spin.setValue(value if type(value) is int and 1 <= value <= 300 else size)
        w.fields[name] = font
        w.fields[name + '_size'] = spin
        widgets = [QLabel(label), font, QLabel('字号'), spin]
        for j, widget in enumerate(widgets):
            grid.addWidget(widget, i, j)
        if i:
            w.secondary = widgets
    position = QComboBox()
    for y, v in [('底部', 'bottom'), ('中部', 'middle'), ('顶部', 'top')]:
        for x, h in [('居中', 'center'), ('靠左', 'left'), ('靠右', 'right')]:
            position.addItem(y + x, v + '-' + h)
    position.setCurrentIndex(max(0, position.findData(prefs.get('position'))))
    w.fields['position'] = position
    margin = QSpinBox()
    margin.setButtonSymbols(QSpinBox.PlusMinus)
    margin.setRange(0, 500)
    value = prefs.get('margin')
    margin.setValue(value if type(value) is int and 0 <= value <= 500 else 40)
    w.fields['margin'] = margin
    for j, widget in enumerate([QLabel('位置'), position, QLabel('上下边距'), margin]):
        grid.addWidget(widget, 2, j)
    options.addWidget(w.toggle)
    options.addWidget(w.panel)
    row(options, None, button('完成', w.advanced.accept))
    w.toggle.toggled.connect(w.show_format)
    w.format.currentIndexChanged.connect(w.show_format)
    w.delivery.currentIndexChanged.connect(w.show_format)
    w.language.changed.connect(w.show_secondary)
    w.language.changed.connect(w.save)
    w.scene.currentIndexChanged.connect(w.show_glossary_hint)
