"""Desktop queue for ASS and SRT subtitle exports."""
import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QLocale, QPoint, QProcess, QProcessEnvironment, QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFontComboBox, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QMenu, QProgressDialog, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
    QSizePolicy, QSpinBox, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from subtitle_inputs import FORMATS, LANGUAGES, LANGUAGE_NAMES, videos
from subtitle_timing import clock_text
from runtime_io import atomic_json
from subtitle_library import load_library, validate_model
from subtitle_paths import DEFAULT_FONT, MODEL
from runtime_install import InstallError, install_runtime
from process_control import new_worker, stop_worker, taskkill_command, terminate_tree
from subtitle_messages import LABELS, chinese_message, english_message
from ai_cli import MODELS as AI_MODELS, PROVIDERS, model_id
from dependency_ui import Dependencies
from download_model import MODELS, download_folder
from setup_guide import ensure_ready

APP = Path(__file__).resolve().parent
STATE = APP.parent / 'control/subtitle-queue.json'
PYTHON = Path(sys.executable)
if sys.platform == 'win32' and PYTHON.with_name('python.exe').is_file():
    PYTHON = PYTHON.with_name('python.exe')
ROLE = Qt.ItemDataRole.UserRole
RAW = ROLE + 1
GLOSSARY = RAW + 1


def system_language():
    locale = QLocale.system()
    languages = locale.uiLanguages()
    primary = QLocale(languages[0]) if languages else locale
    return 'zh' if primary.language() == QLocale.Chinese else 'en'



def preferences(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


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


def video_mark():
    image = QPixmap(224, 168)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#d8f3ea'))
    p.translate(53, 39)
    p.rotate(-10)
    p.drawRoundedRect(-43, -29, 86, 58, 10, 10)
    p.rotate(10)
    p.setBrush(QColor('#ffffff'))
    p.setPen(QPen(QColor('#14755f'), 2))
    p.drawRoundedRect(-34, -23, 79, 56, 9, 9)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#12846a'))
    p.drawPolygon([QPoint(0, -13), QPoint(0, 8), QPoint(17, -3)])
    p.setPen(QPen(QColor('#14755f'), 3, Qt.SolidLine, Qt.RoundCap))
    for left, right, y in [(-21, -7, 16), (0, 32, 16), (-16, 12, 23), (19, 27, 23)]:
        p.drawLine(left, y, right, y)
    p.end()
    image.setDevicePixelRatio(2)
    return image


class SubtitleWindow(QWidget):
    def __init__(self, state=STATE):
        super().__init__()
        self.state = state
        prefs = preferences(state)
        self.ui_language = choice({'auto': '跟随系统', 'zh': '简体中文', 'en': 'English'}, prefs.get('ui_language'))
        self.english_ui = False
        self.restored = False
        self.current = None
        self.stopping = False
        self.closing = False
        self.setWindowTitle('SubMintAI')
        self.setWindowIcon(QIcon(str(APP / 'SubMintAI.ico')))
        if sys.platform == 'win32' and DEFAULT_FONT not in QFontDatabase.families() and os.environ.get('SystemRoot'):
            QFontDatabase.addApplicationFont(str(Path(os.environ['SystemRoot']) / 'Fonts/msyh.ttc'))
        family = DEFAULT_FONT if DEFAULT_FONT in QFontDatabase.families() else QApplication.font().family()
        self.setFont(QFont(family, 10))
        self.resize(860, 590)
        self.setAcceptDrops(True)
        self.setStyleSheet("""
            QWidget#window, QDialog { background: #f6f8fa; }
            QFrame#drop { background: #fcfffe; border: 2px dashed #a5d3c6; border-radius: 16px; }
            QFrame#drop[hover="true"] { background: #e0f6ef; border-color: #11836a; }
            QFrame#choices { background: white; border: 1px solid #dfe6eb; border-radius: 12px; }
            QLabel#dropTitle { font-size: 19px; font-weight: 600; }
            QLabel { color: #23334b; }
            QLabel#hint { color: #56667b; }
            QPushButton, QToolButton, QComboBox, QLineEdit {
                color: #203149; border: 1px solid #d1dce3; background: white;
                border-radius: 7px; padding: 7px 11px; }
            QWidget#queueTools QPushButton { padding: 5px 8px; }
            QFrame#choices QComboBox { min-height: 22px; }
            QComboBox { padding-right: 22px; }
            QSpinBox { min-height: 30px; min-width: 66px; }
            QComboBox::drop-down { width: 24px; border: none; }
            QComboBox::down-arrow { image: url("CHEVRON"); width: 12px; height: 8px; }
            QToolButton::menu-button { border: none; border-left: 1px solid #d1dce3; width: 23px; }
            QToolButton { padding-right: 26px; }
            QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled {
                color: #76849a; background: #e9edf3; }
            QPushButton:hover:enabled, QPushButton:checked, QToolButton:hover { background: #e0f3ed; border-color: #238165; }
            QPushButton:focus, QComboBox:focus, QLineEdit:focus { border-color: #168764; }
            QPushButton#start, QPushButton#add { font-weight: bold; }
            QPushButton#start { min-width: 112px; padding: 11px 16px; }
            QFrame#drop QPushButton { min-width: 100px; padding: 9px 15px; }
            QPushButton#start:enabled, QPushButton#add:enabled { background: #14644f; color: white; border-color: #14644f; }
            QPushButton#start:hover:enabled, QPushButton#add:hover:enabled { background: #0b503d; }
            QTreeWidget { background: white; alternate-background-color: #f7f9fc; color: #203149;
                border: 1px solid #d6dee9; selection-background-color: #d8f0e8; selection-color: #124936; }
            QTreeWidget::item { padding: 8px 5px; }
            QHeaderView::section { background: #e6ebf2; color: #42526a; padding: 7px 5px; border: none; }
            QProgressBar { border: 1px solid #cbd3df; background: white; color: #18362c;
                border-radius: 4px; text-align: center; min-height: 18px; }
            QProgressBar::chunk { background: #83d7b7; }
        """.replace('CHEVRON', (APP / 'chevron.svg').as_posix()))
        self.setObjectName('window')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 22)
        layout.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(32, 32))
        title = QLabel('SubMintAI')
        title.setFont(QFont(family, 16, QFont.Bold))
        self.dependencies = Dependencies(self, PYTHON)
        self.cli_install = QToolButton()
        self.cli_install.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cli_install.setPopupMode(QToolButton.MenuButtonPopup)
        menu = QMenu(self.cli_install)
        menu.addAction('Codex', lambda: self.install_cli('codex'))
        menu.addAction('Claude Code', lambda: self.install_cli('claude'))
        self.cli_install.setMenu(menu)
        self.cli_install.clicked.connect(lambda: self.install_cli('codex'))
        self.cli_worker = new_worker(self)
        self.cli_worker.finished.connect(self.cli_finished)
        self.cli_worker.errorOccurred.connect(self.cli_error)
        self.settings = QDialog(self)
        self.settings.setMinimumWidth(360)
        settings = QVBoxLayout(self.settings)
        settings.setContentsMargins(20, 20, 20, 20)
        settings.setSpacing(14)
        row(settings, QLabel('界面语言'), None, self.ui_language)
        settings.addWidget(self.dependencies)
        settings.addWidget(self.cli_install)
        row(settings, None, button('完成', self.settings.accept))
        self.settings_button = button('设置', self.settings.open)
        row(layout, logo, title, None, self.settings_button)
        self.controls = QFrame()
        self.controls.setObjectName('choices')
        self.advanced = QDialog(self)
        self.advanced.setMinimumWidth(660)
        options = QVBoxLayout(self.advanced)
        options.setContentsMargins(20, 20, 20, 20)
        options.setSpacing(14)
        self.source_language = choice({'auto': '自动识别', **LANGUAGES}, prefs.get('source_language'))
        self.source_language.setMaxVisibleItems(15)
        self.model = QComboBox()
        if MODEL:
            self.add_resource(self.model, MODEL, restoring=True)
        self.scene = choice({'general': '通用'}, 'general')
        for combo, history, selected in [(self.model, 'models', 'model_dir'), (self.scene, 'libraries', 'library')]:
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(15)
            paths = prefs.get(history, [])
            if isinstance(paths, list):
                for name in paths:
                    if isinstance(name, str) and Path(name).is_absolute():
                        self.add_resource(combo, Path(name), restoring=True)
            if combo is self.model:
                combo.setCurrentIndex(combo.findData(prefs.get(selected) or (str(MODEL) if MODEL else '')))
            elif prefs.get(selected):
                combo.setCurrentIndex(max(0, combo.findData(prefs[selected])))
            combo.currentIndexChanged.connect(lambda index, box=combo: box.setToolTip(box.itemData(index, Qt.ToolTipRole) or ''))
            combo.setToolTip(combo.currentData(Qt.ToolTipRole) or '')
        self.language = QComboBox()
        self.language.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.update_targets(prefs.get('language'))
        self.format = choice({'ass': 'ASS', 'srt': 'SRT'}, prefs.get('format'))
        self.delivery = choice({'standalone': '外挂字幕文件', 'mkv': '内挂至新 MKV'}, prefs.get('delivery'))
        self.toggle = QPushButton('字幕样式')
        self.toggle.setCheckable(True)
        self.output = QLineEdit()
        self.output.setClearButtonEnabled(True)
        if isinstance(prefs.get('directory'), str):
            self.output.setText(prefs['directory'])
        self.more = QPushButton('更多选项')
        self.more.setCheckable(True)
        self.more.toggled.connect(self.show_options)
        self.advanced.finished.connect(lambda: self.more.setChecked(False))
        self.advanced.finished.connect(lambda: self.save())
        choices = QGridLayout(self.controls)
        choices.setContentsMargins(18, 14, 18, 18)
        choices.setHorizontalSpacing(16)
        choices.setVerticalSpacing(7)
        for i, (label, box, stretch) in enumerate([('字幕内容', self.language, 4),
                                                     ('输出方式', self.delivery, 4), ('字幕格式', self.format, 2)]):
            caption = QLabel(label)
            caption.setBuddy(box)
            caption.setObjectName('hint')
            choices.addWidget(caption, 0, i)
            choices.addWidget(box, 1, i)
            choices.setColumnStretch(i, stretch)
        choices.addWidget(self.more, 1, 3)
        form = QGridLayout()
        form.setColumnStretch(1, 1)
        form.addWidget(QLabel('源语言'), 0, 0)
        form.addWidget(self.source_language, 0, 1, 1, 3)
        options.addLayout(form)
        import_model = button('导入模型…', self.choose_model)
        import_model.setToolTip('选择 CTranslate2 模型目录或包含一个 ggml-*.bin 的 whisper.cpp 模型目录。只记录路径。')
        import_library = button('导入领域库…', self.choose_library)
        import_library.setToolTip('选择本机领域库 JSON，只保存路径，不复制文件。')
        download = QPushButton('下载模型')
        menu = QMenu(download)
        self.model_groups = {}
        for ggml, backend in ((False, 'faster-whisper · CTranslate2'), (True, 'whisper.cpp · GGML')):
            section = menu.addSection(backend)
            section.setData(backend)
            self.model_groups[ggml] = section
            for name in MODELS:
                if name.startswith('ggml-') == ggml:
                    menu.addAction(name, lambda checked=False, size=name: self.download_model(size))
        download.setMenu(menu)
        self.model_download = download
        form.addWidget(QLabel('识别模型'), 1, 0)
        form.addWidget(self.model, 1, 1)
        form.addWidget(download, 1, 2)
        form.addWidget(import_model, 1, 3)
        form.addWidget(QLabel('领域库'), 2, 0)
        form.addWidget(self.scene, 2, 1, 1, 2)
        form.addWidget(import_library, 2, 3)
        self.ai_cli = choice(PROVIDERS, prefs.get('ai_cli'))
        self.ai_model = QComboBox()
        self.ai_model.setEditable(True)
        self.ai_model.setInsertPolicy(QComboBox.NoInsert)
        self.ai_model.lineEdit().setClearButtonEnabled(True)
        self.ai_model.setMinimumWidth(160)
        self.ai_model.setMaxVisibleItems(12)
        self.ai_models = {}
        saved = prefs.get('ai_models')
        if isinstance(saved, dict):
            for provider in PROVIDERS:
                try:
                    self.ai_models[provider] = model_id(saved.get(provider, ''))
                except ValueError:
                    continue
        self.ai_cli.currentIndexChanged.connect(self.load_ai_models)
        self.ai_cli.currentIndexChanged.connect(self.dependencies.render)
        self.ai_model.editTextChanged.connect(self.remember_ai_model)
        self.ai_settings = QWidget()
        ai_layout = QHBoxLayout(self.ai_settings)
        ai_layout.setContentsMargins(0, 0, 0, 0)
        self.model_lists = {}
        self.model_queries = {}
        self.model_refresh = button('刷新模型', self.refresh_ai_models)
        self.model_delay = QTimer(self)
        self.model_delay.setSingleShot(True)
        self.model_delay.timeout.connect(self.refresh_ai_models)
        self.ai_model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.load_ai_models()
        for widget in (self.ai_cli, QLabel('AI 模型'), self.ai_model, self.model_refresh):
            ai_layout.addWidget(widget)
        ai_layout.setStretch(2, 1)
        self.ai_label = QLabel('翻译工具')
        form.addWidget(self.ai_label, 3, 0)
        form.addWidget(self.ai_settings, 3, 1, 1, 3)
        form.addWidget(QLabel('保存到'), 4, 0)
        form.addWidget(self.output, 4, 1, 1, 2)
        form.addWidget(button('选择目录…', self.choose_output), 4, 3)

        self.panel = QWidget()
        grid = QGridLayout(self.panel)
        grid.setColumnStretch(1, 1)
        grid.setContentsMargins(0, 0, 0, 0)
        self.fields = {}
        self.secondary = []
        for i, (name, label, size) in enumerate([('font', '主字体', 48), ('en_font', '第二行字体', 32)]):
            font = QFontComboBox()
            saved_font = prefs.get(name)
            font.setCurrentFont(QFont(saved_font if isinstance(saved_font, str) else family))
            spin = QSpinBox()
            spin.setButtonSymbols(QSpinBox.PlusMinus)
            spin.setRange(1, 300)
            value = prefs.get(name + '_size')
            spin.setValue(value if type(value) is int and 1 <= value <= 300 else size)
            self.fields[name] = font
            self.fields[name + '_size'] = spin
            widgets = [QLabel(label), font, QLabel('字号'), spin]
            for j, widget in enumerate(widgets):
                grid.addWidget(widget, i, j)
            if i:
                self.secondary = widgets
        position = QComboBox()
        for y, v in [('底部', 'bottom'), ('中部', 'middle'), ('顶部', 'top')]:
            for x, h in [('居中', 'center'), ('靠左', 'left'), ('靠右', 'right')]:
                position.addItem(y + x, v + '-' + h)
        position.setCurrentIndex(max(0, position.findData(prefs.get('position'))))
        self.fields['position'] = position
        margin = QSpinBox()
        margin.setButtonSymbols(QSpinBox.PlusMinus)
        margin.setRange(0, 500)
        value = prefs.get('margin')
        margin.setValue(value if type(value) is int and 0 <= value <= 500 else 40)
        self.fields['margin'] = margin
        for j, widget in enumerate([QLabel('位置'), position, QLabel('上下边距'), margin]):
            grid.addWidget(widget, 2, j)
        options.addWidget(self.toggle)
        options.addWidget(self.panel)
        row(options, None, button('完成', self.advanced.accept))
        self.toggle.toggled.connect(self.show_format)
        self.format.currentIndexChanged.connect(self.show_format)
        self.delivery.currentIndexChanged.connect(self.show_format)
        self.language.currentIndexChanged.connect(self.show_secondary)
        self.scene.currentIndexChanged.connect(self.show_glossary_hint)
        self.show_secondary()
        self.queue_tools = QWidget()
        self.queue_tools.setObjectName('queueTools')
        tools = QHBoxLayout(self.queue_tools)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(6)
        tools.addWidget(button('添加视频…', self.choose_files))
        tools.addWidget(button('添加文件夹…', self.choose_folder))
        tools.addWidget(button('指定原文字幕…', self.choose_english))
        tools.addStretch()
        tools.addWidget(button('上移', lambda: self.move_item(-1)))
        tools.addWidget(button('下移', lambda: self.move_item(1)))
        tools.addWidget(button('移除所选', self.remove_selected))
        tools.addWidget(button('清空列表', self.clear_queue))
        self.source_language.currentIndexChanged.connect(self.show_matching)
        layout.addWidget(self.queue_tools)

        self.queue = QTreeWidget()
        self.queue.setColumnCount(5)
        self.queue.header().moveSection(4, 3)
        self.queue.header().setStretchLastSection(False)
        self.queue.header().setSectionResizeMode(3, QHeaderView.Stretch)
        self.queue.setColumnWidth(4, 88)
        self.queue.setAlternatingRowColors(True)
        self.queue.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.queue.setColumnWidth(0, 304)
        self.queue.setColumnWidth(1, 108)
        self.queue.setColumnWidth(2, 95)
        self.queue.currentItemChanged.connect(self.show_detail)
        self.empty = QFrame()
        self.empty.setObjectName('drop')
        drop = QVBoxLayout(self.empty)
        drop.setSpacing(10)
        drop.addStretch()
        mark = QLabel()
        mark.setPixmap(video_mark())
        drop.addWidget(mark, 0, Qt.AlignHCenter)
        headline = QLabel('拖入视频或文件夹')
        headline.setObjectName('dropTitle')
        drop.addWidget(headline, 0, Qt.AlignHCenter)
        formats = QLabel(' · '.join(ext[1:].upper() for ext in FORMATS))
        formats.setObjectName('hint')
        drop.addWidget(formats, 0, Qt.AlignHCenter)
        drop.addSpacing(8)
        self.pick_video = button('选择视频', self.choose_files)
        self.pick_video.setObjectName('add')
        self.pick_folder = button('选择文件夹', self.choose_folder)
        row(drop, None, self.pick_video, self.pick_folder, None)
        drop.addStretch()
        layout.addWidget(self.empty, 1)
        layout.addWidget(self.queue, 1)
        layout.addWidget(self.controls)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.detail.setWordWrap(True)
        self.detail.setMinimumWidth(1)
        layout.addWidget(self.detail)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        layout.addWidget(self.bar)
        self.start = button('开始生成', self.start_queue)
        self.start.setObjectName('start')
        self.pause = button('暂停队列', self.stop)
        self.pause.setToolTip('停止当前任务，保留可复用的识别和翻译结果')
        self.open = button('打开输出目录', self.open_output)
        self.summary = QLabel()
        self.summary.setObjectName('hint')
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setMinimumWidth(1)
        self.output.textChanged.connect(self.refresh)
        self.ai_cli.currentIndexChanged.connect(self.refresh)
        self.setup_action = button('', self.dependencies.details)
        row(layout, self.summary, None, self.setup_action, self.open, self.pause, self.start)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.process = new_worker(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONIOENCODING', 'utf-8')
        env.insert('PYTHONUTF8', '1')
        self.process.setProcessEnvironment(env)
        self.model.currentIndexChanged.connect(self.dependencies.model_changed)
        self.dependencies.model_changed()
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.started.connect(self.stop_tree)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.error)
        self.labels = []
        for widget in self.findChildren(QLabel) + self.findChildren(QPushButton):
            if widget.text() in LABELS:
                self.labels.append((widget.setText, widget.text()))
            if widget.toolTip() in LABELS:
                self.labels.append((widget.setToolTip, widget.toolTip()))
        for box in (self.ui_language, self.source_language, self.scene,
                    self.delivery, self.fields['position']):
            count = 1 if box in (self.scene, self.ui_language) else box.count()
            for i in range(count):
                self.labels.append((lambda text, b=box, n=i: b.setItemText(n, text), box.itemText(i)))
        self.ui_language.currentIndexChanged.connect(lambda: self.change_language())
        self.change_language(save=False)
        self.delivery.currentIndexChanged.connect(self.refresh)
        pending = prefs.get('pending', [])
        if isinstance(pending, list):
            for task in pending:
                if not isinstance(task, dict):
                    continue
                path, english = task.get('video'), task.get('english')
                if isinstance(path, str) and Path(path).is_absolute() and Path(path).suffix.lower() in FORMATS:
                    if english is None or (isinstance(english, str) and Path(english).is_absolute()
                                           and Path(english).suffix.lower() in ('.srt', '.ass')):
                        self.append(Path(path), english)
        self.restored = bool(self.items())
        self.refresh()
        if self.restored:
            self.show_note(self.t('已恢复上次未完成的队列。点击「继续生成」复用有效缓存。', 'Queue restored. Click Resume to reuse cached results.'))

    def t(self, zh, en):
        return en if self.english_ui else zh

    def message(self, text):
        return english_message(text) if self.english_ui else chinese_message(text)

    def change_language(self, save=True):
        lang = self.ui_language.currentData()
        self.english_ui = (system_language() if lang == 'auto' else lang) == 'en'
        self.advanced.setWindowTitle(self.t('更多选项', 'More options'))
        self.settings.setWindowTitle(self.t('设置', 'Settings'))
        self.cli_install.setText(self.t('安装 CLI + Skill', 'Install CLI + Skill'))
        self.cli_install.setToolTip(self.t(
            '为当前用户安装 submint 命令和 Codex Skill。点箭头可选择 Claude Code。',
            'Install submint on your user PATH and add the Codex Skill. Use the arrow for Claude Code.'))
        for setter, text in self.labels:
            setter(self.t(text, LABELS[text]))
        for combo in (self.model, self.scene):
            for index in range(combo.count()):
                unavailable = combo.itemData(index, RAW)
                if unavailable:
                    combo.setItemText(index, self.t('不可用 · ', 'Unavailable · ') + unavailable)
        self.show_ai_hint()
        self.output.setPlaceholderText(self.t('跟随每个视频保存，留空恢复默认', 'Leave blank to save next to each video'))
        self.queue.setHeaderLabels(self.t(['视频 / 处理步骤', '状态', '本次耗时', '详情 / 结果', '进度'],
                                          ['Video / Step', 'Status', 'Elapsed', 'Details / Output', 'Progress']))
        self.dependencies.render()
        self.update_targets(self.language.currentData())
        self.show_glossary_hint()
        self.show_format()
        for item in self.items():
            self.render_task(item)
            for i in range(item.childCount()):
                self.render_step(item.child(i))
        self.refresh()
        if save:
            if self.items():
                self.show_detail(self.queue.currentItem() or self.queue.topLevelItem(0))
            self.save()

    def show_options(self, checked):
        if checked:
            self.advanced.adjustSize()
            self.advanced.open()
            self.schedule_models()
        else:
            self.model_delay.stop()
            self.advanced.hide()

    def install_cli(self, agent):
        self.cli_install.setEnabled(False)
        self.cli_worker.start(str(PYTHON), ['-X', 'utf8', str(APP / 'submint.py'),
                                            'skill', 'install', '--with-cli', '--agent', agent])

    def cli_error(self, error):
        if error == QProcess.FailedToStart:
            self.cli_finished(-1)

    def cli_finished(self, code, *_):
        self.cli_install.setEnabled(True)
        raw = bytes(self.cli_worker.readAllStandardOutput())
        try:
            result = json.loads(raw)
            if code:
                raise ValueError(result['error'])
            paths = f"CLI  {result['cli']}\nSkill  {result['path']}"
        except (ValueError, KeyError, TypeError) as exc:
            detail = bytes(self.cli_worker.readAllStandardError()).decode('utf8', 'replace').strip()
            QMessageBox.warning(self, self.t('安装失败', 'Installation failed'),
                                detail or (str(exc) if raw else self.cli_worker.errorString()))
            return
        QMessageBox.information(self, self.t('安装完成', 'Installation complete'), paths + '\n\n' + self.t(
            '重启终端后运行 submint --version。重新打开智能体以加载 Skill。',
            'Restart your terminal and run submint --version. Reopen your agent to load the Skill.'))

    def show_model_hints(self, gpus):
        standard = 'NVIDIA' if 'nvidia' in gpus else ''
        ggml = 'Apple Metal' if 'apple' in gpus else 'AMD Vulkan' if 'amd' in gpus else ''
        for cpp, family in ((False, standard), (True, ggml)):
            section = self.model_groups[cpp]
            tag = self.t(f' · {family} 推荐', f' · Recommended for {family}') if family else ''
            section.setText(section.data() + tag)
        if standard or ggml:
            model = 'small' if standard else 'ggml-small'
            self.model.setPlaceholderText(self.t(f'推荐 {model}', f'Try {model}'))
        else:
            self.model.setPlaceholderText(self.t('未选择模型', 'No model selected'))
        self.model_download.setToolTip(self.t(
            '普通型号使用 faster-whisper，ggml- 型号使用 whisper.cpp。可在「环境检测」查看安装引导。',
            'Standard models use faster-whisper. Models starting with ggml- use whisper.cpp. See Dependencies for setup.'))

    def items(self):
        return [self.queue.topLevelItem(i) for i in range(self.queue.topLevelItemCount())]

    def language_name(self, code):
        if self.english_ui:
            return LANGUAGE_NAMES.get(code, code.upper())
        return '英文' if code == 'en' else LANGUAGES.get(code, code.upper())

    def update_targets(self, selected):
        self.dual = {'bilingual': 'zh', 'bilingual-en': 'en'}
        for index in range(1, self.scene.count()):
            info = self.scene.itemData(index, GLOSSARY)
            if info:
                name, code = info
                self.scene.setItemText(index, f'{self.language_name(code)} · {name}')
                if code != 'zh':
                    self.dual['bilingual-' + code] = code
        with QSignalBlocker(self.language):
            self.language.clear()
            self.language.addItem(self.t('仅原文', 'Source only'), 'en')
            for mode, code in self.dual.items():
                self.language.addItem(self.t('原文 + ', 'Source + ') + self.language_name(code), mode)
            self.language.setCurrentIndex(max(0, self.language.findData(selected)))
        self.show_matching()

    def show_glossary_hint(self):
        info = self.scene.currentData(GLOSSARY)
        target = self.dual.get(self.language.currentData())
        hint = self.scene.currentData(Qt.ToolTipRole) or ''
        if target and info and info[1] != target:
            hint += '\n' + self.t('目标语言不同，此库的术语和整句译文不会生效。',
                                  'The target language differs. Terms and phrases from this glossary will be ignored.')
        self.scene.setToolTip(hint)

    def show_matching(self):
        code = self.source_language.currentData()
        for mode, target in self.dual.items():
            item = self.language.model().item(self.language.findData(mode))
            item.setEnabled(code != target)
        if self.dual.get(self.language.currentData()) == code:
            self.language.setCurrentIndex(self.language.findData('en'))
        tags = {'auto': '.en、.eng、.orig', 'en': '.en、.eng', 'zh': '.orig'}.get(code, '.' + code)
        self.source_language.setToolTip(self.t(f'自动匹配同名的 {tags} 原文字幕（SRT / ASS），未找到时将识别语音。',
                                 f'Match {tags.replace("、", ", ")} subtitles (SRT / ASS) by filename, otherwise transcribe audio.'))

    def load_ai_models(self):
        provider = self.ai_cli.currentData()
        self.ai_model.setEnabled(provider != 'deepseek')
        self.model_refresh.setVisible(provider != 'deepseek')
        self.set_model_list(self.ai_models.get(provider, '') if provider != 'deepseek' else '')
        self.schedule_models()

    def schedule_models(self):
        self.model_delay.stop()
        provider = self.ai_cli.currentData()
        if self.more.isChecked() and self.language.currentData() in self.dual and provider != 'deepseek' and provider not in self.model_lists:
            self.model_delay.start(150)

    def refresh_ai_models(self):
        provider = self.ai_cli.currentData()
        if provider == 'deepseek' or provider in self.model_queries or self.language.currentData() not in self.dual:
            return
        self.model_delay.stop()
        worker = new_worker(self)
        self.model_queries[provider] = worker
        worker.finished.connect(lambda code, _: self.models_ready(provider, worker, code))
        worker.errorOccurred.connect(lambda err: self.models_ready(provider, worker, -1)
                                     if err == QProcess.FailedToStart else None)
        timeout = QTimer(worker)
        timeout.setSingleShot(True)
        timeout.timeout.connect(lambda: stop_worker(worker))
        timeout.start(25000)
        self.show_ai_hint()
        worker.start(str(PYTHON), ['-B', str(APP / 'provider_models.py'), provider])

    def models_ready(self, provider, worker, code):
        if self.model_queries.get(provider) is not worker:
            return
        del self.model_queries[provider]
        try:
            result = json.loads(bytes(worker.readAllStandardOutput())) if not code else {}
            models = result['models']
            if not isinstance(models, list) or not models or not all(model_id(m) for m in models):
                raise ValueError()
            source = result['source']
            if source not in ('cli', 'local', 'cache'):
                raise ValueError()
            self.model_lists[provider] = (models, source)
        except (KeyError, ValueError, TypeError):
            previous = self.model_lists.get(provider)
            if previous and previous[1] != 'preset':
                self.model_lists[provider] = (previous[0], 'cache')
            else:
                self.model_lists[provider] = (AI_MODELS[provider], 'preset')
        worker.deleteLater()
        if provider == self.ai_cli.currentData():
            self.set_model_list(self.ai_model.currentText())

    def set_model_list(self, text):
        provider = self.ai_cli.currentData()
        models, _ = self.model_lists.get(provider, ((), ''))
        editor = self.ai_model.lineEdit()
        cursor = editor.cursorPosition()
        self.ai_model.blockSignals(True)
        self.ai_model.clear()
        self.ai_model.addItems(models)
        self.ai_model.setCurrentIndex(self.ai_model.findText(text))
        self.ai_model.setEditText(text)
        editor.setCursorPosition(cursor if editor.hasFocus() else len(text))
        self.ai_model.blockSignals(False)
        self.show_ai_hint()

    def show_ai_hint(self):
        provider = self.ai_cli.currentData()
        busy = provider in self.model_queries
        self.model_refresh.setEnabled(not busy)
        self.model_refresh.setText(self.t('刷新中…', 'Refreshing…') if busy else self.t('刷新模型', 'Refresh models'))
        if provider == 'deepseek':
            placeholder = self.t('使用 DSH 配置的模型', 'Use DSH configuration')
            hint = self.t('请在 DeepSeek Harness 中配置翻译和校对模型。', 'Set the model in DeepSeek Harness.')
        else:
            placeholder = self.t('使用 CLI 默认模型', 'Use CLI default')
            source = self.model_lists.get(provider, ((), ''))[1]
            hint = {
                'cache': self.t('使用缓存的模型列表。', 'Using cached models.'),
                'local': self.t('来自本地配置或安装包，账号权限可能不同。', 'Local suggestions. Account access may vary.'),
                'preset': self.t('未获取到模型列表，显示示例。', 'Catalog unavailable. Showing examples.'),
                'cli': self.t('来自所选 CLI。', 'Reported by the selected CLI.'),
            }.get(source, '')
            hint += self.t('可输入模型 ID，清空恢复默认。', ' Type a model ID or clear to reset.')
        self.ai_model.lineEdit().setPlaceholderText(placeholder)
        self.ai_model.setToolTip(hint)

    def remember_ai_model(self, text):
        try:
            self.ai_models[self.ai_cli.currentData()] = model_id(text.strip())
        except ValueError:
            pass

    def show_secondary(self):
        self.schedule_models()
        self.show_glossary_hint()
        bilingual = self.language.currentData() in self.dual
        self.ai_label.setVisible(bilingual)
        self.ai_settings.setVisible(bilingual)
        for widget in self.secondary:
            widget.setVisible(bilingual)
        if hasattr(self, 'summary'):
            self.refresh()

    def show_format(self):
        styled = self.format.currentData() == 'ass'
        self.toggle.setVisible(styled)
        self.panel.setVisible(styled and self.toggle.isChecked())
        self.delivery.setToolTip(self.t('仅保留原画、全部原音轨和新字幕，不重新编码，不带原字幕轨', 'Copy video and all audio without re-encoding. Replace subtitles.') if self.delivery.currentData() == 'mkv'
                               else self.t('单独保存字幕，原视频保持不变', 'Save subtitles separately. Keep the original video unchanged.'))

    def options(self):
        scene = self.scene.currentData()
        values = {'source_language': self.source_language.currentData(), 'scene': scene,
                  'language': self.language.currentData(), 'format': self.format.currentData(),
                  'delivery': self.delivery.currentData(), 'ai_cli': self.ai_cli.currentData()}
        if self.language.currentData() in self.dual and self.ai_model.currentText().strip():
            values['ai_model'] = self.ai_model.currentText().strip()
        if self.model.currentData():
            values['model_dir'] = self.model.currentData()
        if scene != 'general':
            values.update(scene='general', library=scene)
        for name, widget in self.fields.items():
            if isinstance(widget, QFontComboBox):
                values[name] = widget.currentFont().family()
            elif isinstance(widget, QSpinBox):
                values[name] = widget.value()
            else:
                values[name] = widget.currentData()
        return values

    def save(self):
        try:
            pending = [dict(video=item.data(0, ROLE), english=item.data(2, ROLE))
                       for item in self.items() if not item.data(1, ROLE)]
            settings = self.options()
            settings.pop('ai_model', None)
            atomic_json(self.state, dict(settings, ai_models=self.ai_models, ui_language=self.ui_language.currentData(),
                        directory=self.output.text().strip(), pending=pending,
                        models=[self.model.itemData(i) for i in range(self.model.count())],
                        libraries=[self.scene.itemData(i) for i in range(1, self.scene.count())]))
        except OSError as exc:
            self.show_note(self.t(f'无法保存队列，请检查目录权限或剩余空间。{exc}', f'Cannot save queue. Check permissions and disk space. {exc}'))

    def add_resource(self, combo, path, restoring=False):
        missing = False
        info = None
        try:
            if combo is self.model:
                path = validate_model(path)
                label = path.name
            else:
                library = load_library(path)
                label = library['name']
                info = (label, library.get('language', 'zh'))
        except (ValueError, OSError) as exc:
            if not restoring:
                QMessageBox.warning(self, self.t('导入失败', 'Import failed'), self.message(str(exc)))
                return
            missing = True
            label = self.t('不可用 · ', 'Unavailable · ') + path.name
        index = combo.findData(str(path))
        if index < 0:
            index = combo.count()
            combo.addItem(label, str(path))
        else:
            combo.setItemText(index, label)
        combo.setItemData(index, str(path), Qt.ToolTipRole)
        combo.setItemData(index, path.name if missing else None, RAW)
        if combo is not self.model:
            combo.setItemData(index, info, GLOSSARY)
        if not restoring:
            combo.setCurrentIndex(index)
            if combo is self.scene:
                self.update_targets(self.language.currentData())
                self.show_secondary()
            self.save()

    def run_download(self, label, script, argument=None, progress=False):
        initial = label if progress else label + '\n' + self.t('正在获取文件信息…', 'Getting file sizes…')
        dialog = QProgressDialog(initial, self.t('取消', 'Cancel'), 0, 100 if progress else 0, self)
        dialog.setWindowTitle('SubMintAI')
        dialog.setWindowIcon(self.windowIcon())
        dialog.setMinimumWidth(360)
        worker = new_worker(dialog)
        worker.setProcessEnvironment(self.process.processEnvironment())

        def update():
            while worker.canReadLine():
                try:
                    event = json.loads(bytes(worker.readLine()))
                    value = event['percent']
                except (ValueError, KeyError, TypeError):
                    continue
                if type(value) is not int or not 0 <= value < 100:
                    continue
                done, total = event.get('done'), event.get('total')
                if type(done) is int and type(total) is int and 0 <= done <= total and total > 0:
                    status = f'{done / 1e6:,.1f} / {total / 1e6:,.1f} MB'
                    if done == total:
                        status += self.t(' · 校验中…', ' · Verifying…')
                    dialog.setLabelText(label + '\n' + status)
                if not dialog.maximum():
                    dialog.setRange(0, 100)
                dialog.setValue(value)

        worker.readyReadStandardOutput.connect(update)
        worker.finished.connect(lambda code, status: dialog.done(1 if code == 0 and status == QProcess.NormalExit else 2))
        worker.errorOccurred.connect(lambda _: dialog.done(2))
        args = [str(APP / script)]
        if argument is not None:
            args.append(str(argument))
        worker.start(str(PYTHON), args)
        result = dialog.exec()
        stop_worker(worker)
        dialog.deleteLater()
        return result

    def download_model(self, name):
        label = self.t(f'正在从 Hugging Face 下载 {name}…', f'Downloading {name} from Hugging Face…')
        result = self.run_download(label, 'download_model.py', name)
        if result == 1:
            self.add_resource(self.model, download_folder(name))
        elif result == 2:
            QMessageBox.warning(self, self.t('下载失败', 'Download failed'),
                                self.t('请检查网络和磁盘空间，或导入本地模型。', 'Check your connection and disk space, or import a local model.'))

    def download_ffmpeg(self):
        if self.current or not self.dependencies.media_missing():
            return
        label = self.t('正在下载并校验 FFmpeg…', 'Downloading and verifying FFmpeg…')
        self.install_runtime('ffmpeg', 'FFmpeg', label)

    def install_whisper_cpp(self):
        if self.current:
            return
        label = self.t('正在下载并编译 whisper.cpp…', 'Downloading and building whisper.cpp…')
        result = self.run_download(label, 'install_whisper_cpp.py', progress=True)
        if result == 1:
            self.dependencies.scan()
        elif result == 2:
            QMessageBox.warning(self, 'whisper.cpp', self.t(
                '安装失败。请检查网络、构建工具和磁盘空间，或手动安装 whisper-cli 后重新检测。',
                'Installation failed. Check the network, build tools and free space, or install whisper-cli manually and recheck.'))

    def download_cuda(self):
        if self.current or self.dependencies.results.get('cuda') != 'runtime':
            return
        title = self.t('GPU 运行库', 'GPU libraries')
        label = self.t('正在下载并校验 NVIDIA 运行库…', 'Downloading and verifying NVIDIA libraries…')
        self.install_runtime('cuda', title, label, accept_nvidia_license=True)

    def install_runtime(self, component, title, label, *, accept_nvidia_license=False):
        try:
            installed = install_runtime(component, accept_nvidia_license=accept_nvidia_license,
                                        run_download=lambda script, work: self.run_download(label, script, work, progress=True))
        except InstallError as exc:
            QMessageBox.warning(self, title, self.t(exc.zh, str(exc)))
            return
        except RuntimeError as exc:
            QMessageBox.warning(self, title, str(exc))
            return
        except OSError:
            QMessageBox.warning(self, title, self.t(
                '下载、校验或安装失败。请检查网络、目录权限和磁盘空间。',
                'Download, verification or installation failed. Check network access, permissions and free space.'))
            return
        if installed:
            self.dependencies.scan()

    def choose_model(self):
        folder = QFileDialog.getExistingDirectory(self, self.t('选择 CTranslate2 或 whisper.cpp 模型目录', 'Choose a CTranslate2 or whisper.cpp model folder'))
        if folder:
            self.add_resource(self.model, Path(folder))

    def choose_library(self):
        name, _ = QFileDialog.getOpenFileName(self, self.t('选择领域库', 'Choose glossary'), '', self.t('领域库 (*.json)', 'Glossary (*.json)'))
        if name:
            self.add_resource(self.scene, Path(name))

    def choose_output(self):
        folder = QFileDialog.getExistingDirectory(self, self.t('选择字幕目录', 'Choose output folder'), self.output.text())
        if folder:
            self.output.setText(folder)

    def choose_files(self):
        names, _ = QFileDialog.getOpenFileNames(self, self.t('选择视频', 'Choose videos'), '', self.t('视频 (', 'Videos (') + ' '.join('*' + ext for ext in FORMATS) + ')')
        if names:
            self.add(names)

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, self.t('添加文件夹及所有子文件夹中的视频', 'Add videos from folder and subfolders'))
        if folder:
            self.add([folder])

    def choose_english(self):
        selected = self.queue.selectedItems()
        if len(selected) != 1 or selected[0].data(1, ROLE):
            self.show_note(self.t('请先选中一个尚未完成的视频。移除后重新添加可恢复自动匹配。', 'Select one unfinished video. Remove and re-add it to restore automatic matching.'))
            return
        item = selected[0]
        name, _ = QFileDialog.getOpenFileName(self, self.t('选择原文字幕', 'Choose source subtitles'), str(Path(item.data(0, ROLE)).parent), self.t('原文字幕 (*.srt *.ass)', 'Source subtitles (*.srt *.ass)'))
        if name:
            item.setData(2, ROLE, name)
            item.setData(1, RAW, '待处理')
            item.setData(3, RAW, '')
            self.render_task(item)
            self.show_detail(item)
            self.save()

    def dragEnterEvent(self, event):
        if not self.current and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            self.highlight_drop(True)

    def highlight_drop(self, active):
        self.empty.setProperty('hover', active)
        self.empty.style().unpolish(self.empty)
        self.empty.style().polish(self.empty)

    def dragLeaveEvent(self, event):
        self.highlight_drop(False)

    def dropEvent(self, event):
        self.highlight_drop(False)
        if not self.current:
            self.add([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])
            event.acceptProposedAction()

    def append(self, path, english=None):
        item = QTreeWidgetItem([f'{path.name}  ·  {path.parent.name}', '', '—', ''])
        item.setData(0, ROLE, str(path))
        item.setData(2, ROLE, english)
        self.render_task(item)
        item.setToolTip(0, str(path))
        self.queue.addTopLevelItem(item)

    def add(self, paths):
        known = {Path(item.data(0, ROLE)) for item in self.items() if not item.data(1, ROLE)}
        before = len(known)
        try:
            for path in videos(paths):
                if path not in known:
                    self.append(path)
                    known.add(path)
        except OSError as exc:
            QMessageBox.warning(self, self.t('读取视频失败', 'Could not read video'), self.message(str(exc)))
        self.refresh()
        count = len(known) - before
        if count:
            if not self.queue.currentItem():
                self.queue.setCurrentItem(self.queue.topLevelItem(0))
            self.detail.clear()
            self.detail.hide()
        else:
            self.show_note(self.t('没有新增视频，请检查格式或是否重复添加。', 'No new videos. Check file formats and duplicates.'))
        self.save()

    def move_item(self, delta):
        index = self.queue.indexOfTopLevelItem(self.selected_task())
        if index >= 0 and 0 <= index + delta < self.queue.topLevelItemCount():
            item = self.queue.takeTopLevelItem(index)
            self.queue.insertTopLevelItem(index + delta, item)
            self.queue.setCurrentItem(item)
            self.save()

    def clear_queue(self):
        self.queue.clear()
        self.refresh()
        self.save()

    def remove_selected(self):
        for item in self.queue.selectedItems():
            if not item.parent():
                self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(item))
        self.refresh()
        self.save()

    def selected_task(self):
        item = self.queue.currentItem()
        return item.parent() or item if item else None

    def destination(self, item):
        return Path(self.output.text().strip()) if self.output.text().strip() else Path(item.data(0, ROLE)).parent

    def open_output(self, *_):
        item = self.selected_task() or self.current or self.queue.topLevelItem(0)
        if item:
            folder = Path(item.data(3, ROLE)).parent if item.data(3, ROLE) else self.destination(item)
            if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                self.show_note(self.t(f'暂时无法打开目录，请确认该目录已创建。{folder}', f'Cannot open folder. Check that it exists. {folder}'))

    def show_note(self, text):
        self.detail.setText(text)
        self.detail.setVisible(bool(text))

    def show_detail(self, item):
        if item:
            self.show_note(item.text(3) or item.data(0, ROLE) or item.text(0))

    def refresh(self):
        items = self.items()
        done = sum(bool(item.data(1, ROLE)) for item in items)
        failed = sum(item.data(1, RAW) == '失败' for item in items)
        if not items:
            self.restored = False
            self.stopping = False
        if done or failed or self.current or self.restored:
            summary = self.t(f'已完成 {done} / {len(items)}', f'Completed {done} / {len(items)}')
            if failed:
                summary += self.t(f' · 失败 {failed}', f' · Failed {failed}')
        else:
            folder = self.output.text().strip()
            summary = (self.t('保存到 ', 'Save to ') + folder if folder else
                       self.t('默认保存在视频所在目录', 'Save beside each video'))
        if self.language.currentData() in self.dual and not self.current:
            summary = self.t('翻译与校对', 'Translation and review') + ' · ' + self.ai_cli.currentText() + '    ' + summary
        self.summary.setText(summary)
        self.summary.setToolTip(summary)
        self.controls.setEnabled(not self.current)
        self.queue_tools.setVisible(bool(items))
        self.queue_tools.setEnabled(not self.current)
        self.empty.setVisible(not items)
        self.queue.setVisible(bool(items))
        self.pause.setVisible(bool(self.current))
        self.open.setVisible(bool(done))
        self.bar.setVisible(bool(self.current))
        self.pause.setEnabled(bool(self.current) and not self.stopping)
        self.open.setEnabled(bool(items))
        blocked = self.dependencies.media_missing() and self.delivery.currentData() == 'mkv'
        checking = self.dependencies.worker.state() != QProcess.NotRunning
        missing_ai = self.language.currentData() in self.dual and self.dependencies.results.get(self.ai_cli.currentData())
        self.setup_action.setVisible(not self.current and not checking and bool(blocked or missing_ai))
        self.setup_action.setText(self.t('安装 FFmpeg', 'Set up FFmpeg') if blocked else
                                  self.t('配置翻译工具', 'Set up translation'))
        self.start.setEnabled(not self.current and done < len(items) and not blocked and not checking)
        self.start.setToolTip(self.t('请先安装 FFmpeg，或改用外挂字幕',
                                     'Install FFmpeg or choose sidecar output.') if blocked else '')
        resume = failed or self.stopping or self.restored
        self.start.setText(self.t('继续生成', 'Resume') if resume else self.t('开始生成', 'Start'))
        if not items:
            self.detail.clear()
            self.detail.hide()
            self.bar.setRange(0, 100)
            self.bar.setValue(0)

    def start_queue(self):
        pending = [item for item in self.items() if not item.data(1, ROLE)]
        if pending and not self.current and ensure_ready(self, pending):
            self.begin()

    def begin(self):
        if self.current or self.dependencies.worker.state() != QProcess.NotRunning:
            return
        if self.dependencies.media_missing() and self.delivery.currentData() == 'mkv':
            self.dependencies.details()
            return
        opts = self.options()
        try:
            model_id(opts.get('ai_model', ''))
        except ValueError:
            QMessageBox.warning(self, self.t('AI 模型', 'AI model'),
                                self.t('请输入有效的模型 ID，或清空以使用 CLI 默认模型。',
                                       'Enter a valid model ID or clear the field to use the CLI default.'))
            self.more.setChecked(True)
            return
        try:
            if 'library' in opts:
                load_library(Path(opts['library']))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, self.t('请重新选择模型或领域库', 'Choose another model or glossary'), self.message(str(exc)))
            self.more.setChecked(True)
            return
        if opts['format'] == 'ass' and opts['language'] in self.dual and opts['en_font_size'] >= opts['font_size']:
            QMessageBox.warning(self, self.t('字号设置', 'Font size'), self.t('请在字幕样式中将第二行字号调至小于主字幕字号。', 'Choose a smaller font size for the second line.'))
            self.more.setChecked(True)
            self.toggle.setChecked(True)
            return
        if self.output.text().strip() and not Path(self.output.text().strip()).is_absolute():
            QMessageBox.warning(self, self.t('保存位置', 'Output folder'), self.t('请选择完整目录，或留空保存到各视频旁。', 'Choose an absolute path or leave blank to save next to each video.'))
            self.more.setChecked(True)
            return
        self.stopping = False
        self.restored = False
        self.pending = [item for item in self.items() if not item.data(1, ROLE)]
        self.args = []
        for name, value in opts.items():
            self.args += ['--' + name.replace('_', '-'), str(value)]
        self.save()
        self.advance()

    def advance(self):
        if self.stopping or not self.pending:
            self.refresh()
            return
        self.current = item = self.pending.pop(0)
        item.setData(3, ROLE, None)
        item.takeChildren()
        item.setText(4, '—')
        self.queue.setCurrentItem(item)
        self.report('正在启动', '准备处理 ' + item.text(0))
        self.bar.setRange(0, 0)
        self.started = time.monotonic()
        self.tick()
        self.timer.start(1000)
        self.refresh()
        self.buffer = b''
        self.error_line = ''
        english = ['--english', item.data(2, ROLE)] if item.data(2, ROLE) else []
        self.process.start(str(PYTHON), ['-u', str(APP / 'fast_subtitles.py'), item.data(0, ROLE),
                           '--output', str(self.destination(item)), *english, *self.args])

    def tick(self):
        if self.current:
            self.current.setText(2, clock_text(time.monotonic() - self.started))

    def report(self, stage, message):
        self.current.setData(1, RAW, stage)
        self.current.setData(3, RAW, message)
        self.render_task(self.current)
        self.show_note(self.current.text(3))

    def render_task(self, item):
        stage = item.data(1, RAW) or '待处理'
        item.setText(1, self.message('并行处理中' if ' + ' in stage else stage))
        item.setToolTip(1, self.message(stage))
        detail = self.message(item.data(3, RAW) or '')
        if stage == '待处理' and item.data(2, ROLE):
            detail = self.t('原文字幕 · ', 'Source · ') + item.data(2, ROLE)
        item.setText(3, detail)
        item.setToolTip(3, detail)

    def show_steps(self, steps):
        item = self.current
        first = not item.childCount()
        while item.childCount() > len(steps):
            item.takeChild(item.childCount() - 1)
        for index, step in enumerate(steps):
            child = item.child(index)
            if child is None:
                child = QTreeWidgetItem(item)
                child.setFlags(Qt.ItemIsEnabled)
            child.setData(0, RAW, step)
            self.render_step(child)
        if first and steps:
            item.setExpanded(True)
            self.queue.scrollToItem(item, QTreeWidget.PositionAtTop)

    def render_step(self, child):
        step = child.data(0, RAW)
        seconds = step.get('seconds', 0)
        elapsed = self.message(f'{seconds:.2f} 秒') if seconds < 60 else clock_text(seconds)
        status = step['status']
        percent = step.get('percent')
        child.setText(0, self.message(step['name']))
        child.setText(1, self.message(status))
        child.setText(2, '—' if status == '等待中' else elapsed)
        child.setText(3, self.message(step.get('detail', '')))
        child.setToolTip(3, child.text(3))
        child.setText(4, '—' if percent is None else f'{percent:g}%')
        color = {'进行中': '#105cad', '完成': '#126043', '失败': '#ac3026'}.get(status, '#556477')
        child.setForeground(1, QColor(color))
        child.setForeground(4, QColor(color))

    def read(self, final=False):
        self.buffer += bytes(self.process.readAllStandardOutput())
        lines = self.buffer.split(b'\n')
        self.buffer = b'' if final else lines.pop()
        for line in lines:
            if not self.current or self.stopping or not line.strip():
                continue
            try:
                info = json.loads(line)
            except ValueError:
                self.error_line = line.decode('utf-8', errors='replace').strip()[-350:]
                continue
            if not isinstance(info, dict) or 'stage' not in info:
                continue
            self.report(str(info['stage']), str(info.get('message', '')))
            if info.get('steps'):
                self.show_steps(info['steps'])
            percent = info.get('percent')
            if info['stage'] != '失败' and isinstance(percent, (float, int)) and 0 <= percent <= 100:
                self.current.setText(4, f'{percent:g}%')
                self.bar.setRange(0, 100)
                self.bar.setValue(round(percent))
            if isinstance(info.get('output'), str):
                self.current.setData(3, ROLE, info['output'])

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.error_line = self.process.errorString()
            self.finished(-1, QProcess.CrashExit)

    def finished(self, code, status):
        self.read(final=True)
        self.timer.stop()
        self.tick()
        self.bar.setRange(0, 100)
        if self.stopping:
            self.report('已暂停', '已停止当前任务，点击「继续生成」复用有效缓存。')
        elif code == 0 and status == QProcess.NormalExit:
            self.bar.setValue(100)
            self.current.setText(4, '100%')
            self.current.setData(1, ROLE, True)
            stage = '已跳过' if self.current.data(1, RAW) == '已跳过' else '已完成'
            message = self.current.data(3, RAW) or ''
            output = self.current.data(3, ROLE)
            if output:
                note = '原文与译文语言相同，仅导出原文 · '
                message = note + output if message.startswith(note) else output
            self.report(stage, message)
        else:
            reason = self.current.data(3, RAW) if self.current.data(1, RAW) == '失败' else self.error_line
            self.report('失败', reason or f'进程退出码 {code}')
        for i in range(self.current.childCount()):
            step = self.current.child(i)
            if step.data(0, RAW)['status'] == '进行中':
                step.setData(0, RAW, dict(step.data(0, RAW), status='已暂停' if self.stopping else '已结束'))
                self.render_step(step)
                step.setForeground(1, QColor('#556477'))
        self.current = None
        self.save()
        self.advance()
        if self.closing:
            self.close()

    def stop(self):
        if not self.current or self.stopping:
            return
        self.stopping = True
        self.pause.setEnabled(False)
        self.report('停止中', '正在停止当前任务及其子进程…')
        if self.process.state() != QProcess.Starting:
            self.stop_tree()

    def stop_tree(self):
        pid = self.process.processId()
        if not self.stopping or not pid:
            return
        if sys.platform == 'win32':
            self.killer = QProcess(self)
            self.killer.finished.connect(self.stopped)
            self.killer.errorOccurred.connect(lambda _: self.stopped(-1))
            exe, *args = taskkill_command(pid)
            self.killer.start(exe, args)
        elif not terminate_tree(pid):
            self.stopped(-1)

    def stopped(self, code):
        if code and self.stopping and self.current and self.process.state() == QProcess.Running:
            self.stopping = False
            self.closing = False
            self.report('停止失败', '任务仍在运行，请重试暂停。')
            self.refresh()

    def closeEvent(self, event):
        if self.cli_worker.state() != QProcess.NotRunning:
            event.ignore()
            return
        if self.current:
            event.ignore()
            if self.stopping or QMessageBox.question(self, self.t('正在处理', 'Processing'), self.t('停止并保留队列后关闭？', 'Stop processing, save the queue and close?')) != QMessageBox.Yes:
                return
            if self.current:
                self.closing = True
                self.stop()
                return
        self.model_delay.stop()
        for worker in list(self.model_queries.values()):
            stop_worker(worker)
        self.dependencies.shutdown()
        self.save()
        event.accept()


def main(argv=None, ui_language=None):
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setApplicationName('SubMintAI')
    app.setWindowIcon(QIcon(str(APP / 'SubMintAI.ico')))
    window = SubtitleWindow()
    if ui_language:
        window.ui_language.setCurrentIndex(window.ui_language.findData(ui_language))
    if len(argv) > 1:
        window.add(argv[1:])
    window.show()
    window.dependencies.scan()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
