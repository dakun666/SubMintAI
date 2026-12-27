"""SubMintAI desktop controller and worker lifecycle."""
import json
import sys
import time
from pathlib import Path

from PySide6.QtCore import QLocale, QProcess, QProcessEnvironment, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFontComboBox, QLabel, QMessageBox, QProgressDialog,
    QPushButton, QSpinBox, QTreeWidget, QTreeWidgetItem, QWidget,
)

from desktop_sources import TrackScanner, VideoItem, fill_source_menu, track_label
from desktop_ui import build_desktop
from embedded_subtitles import Track
from subtitle_job import worker_args
from subtitle_inputs import FORMATS, LANGUAGES, LANGUAGE_NAMES, match_source, videos
from subtitle_timing import clock_text
from runtime_io import atomic_json
from subtitle_library import load_library, validate_model
from subtitle_paths import MODEL
from runtime_install import InstallError, install_runtime
from process_control import new_worker, stop_worker, taskkill_command, terminate_tree
from subtitle_messages import LABELS, chinese_message, english_message
from ai_cli import MODELS as AI_MODELS, model_id
from dependency_ui import Dependencies
from download_model import download_folder
from setup_guide import SetupDialog, valid_model

APP = Path(__file__).resolve().parent
STATE = APP.parent / 'control/desktop.json'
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


class SubtitleWindow(QWidget):
    def __init__(self, state=STATE):
        super().__init__()
        self.state = state
        prefs = preferences(state)
        self.english_ui = False
        self.restored = False
        self.current = None
        self.stopping = False
        self.closing = False
        self.setWindowTitle('SubMintAI')
        self.setWindowIcon(QIcon(str(APP / 'SubMintAI.ico')))
        self.setup_seen = prefs.get('setup_seen') is True
        self.guide = None
        self.waiting = False
        self.scanner = TrackScanner(self)
        self.scanner.ready.connect(self.tracks_ready)
        self.scanner.idle.connect(self.resume_start)
        self.dependencies = Dependencies(self, PYTHON)
        self.dependencies.changed.connect(self.media_checked)
        build_desktop(self, prefs, MODEL)
        self.cli_worker = new_worker(self)
        self.cli_worker.finished.connect(self.cli_finished)
        self.cli_worker.errorOccurred.connect(self.cli_error)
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
        for widget in self.findChildren(QLabel) + self.findChildren(QPushButton) + [self.set_source]:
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
                        track = task.get('subtitle_track')
                        if track is not None and (type(track) is not int or track < 0):
                            continue
                        manual = 'transcribe' if task.get('transcribe') is True else track
                        self.append(Path(path), english or manual)
        self.restored = bool(self.items())
        self.refresh()
        if not self.restored:
            self.pick_video.setFocus()
        else:
            self.queue.setCurrentItem(self.queue.topLevelItem(0))
            self.show_note(self.t('已恢复未完成的队列。', 'Unfinished queue restored.'))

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
        self.output.setPlaceholderText(self.t('视频所在目录', 'Beside each video'))
        self.output.setAccessibleName(self.t('保存到', 'Save to'))
        self.set_source.setToolTip(self.t('点击选择外挂文件，点箭头选择内挂字幕或语音识别。',
                                         'Choose a subtitle file. Use the arrow for embedded tracks or transcription.'))
        for control in (self.pick_video, self.pick_folder, self.set_source, self.settings_button):
            control.setMinimumWidth(control.sizeHint().width())
        for control in (self.up, self.down, self.remove, self.clear, self.browse):
            control.setAccessibleName(control.toolTip())
        self.queue.setHeaderLabels(self.t(['视频 / 处理步骤', '状态', '本次耗时', '来源 / 结果', '进度'],
                                          ['Video / Step', 'Status', 'Elapsed', 'Source / Output', 'Progress']))
        self.update_targets(','.join(self.language.selected))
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
        labels = {'source': self.t('原文', 'Source'), 'zh': self.language_name('zh'), 'en': self.language_name('en')}
        for index in range(1, self.scene.count()):
            info = self.scene.itemData(index, GLOSSARY)
            if info:
                name, code = info
                labels[code] = self.language_name(code)
                self.scene.setItemText(index, f'{labels[code]} · {name}')
        self.language.populate(labels, selected, self.t('选择 1 至 2 项', 'Select one or two'))
        self.show_matching()

    @property
    def targets(self):
        selected = set(self.language.selected) - {'source'}
        language = self.source_language.currentData()
        if language in selected and not any(self.track_overrides_language(item, language) for item in self.items()):
            selected.discard(language)
        return selected

    @staticmethod
    def track_overrides_language(item, language):
        if not item.data(1, ROLE) and type(item.manual) is int:
            track = item.source(language)
            return track is None or track.language not in ('auto', language)
        return False

    def show_glossary_hint(self):
        info = self.scene.currentData(GLOSSARY)
        hint = self.scene.currentData(Qt.ToolTipRole) or ''
        if self.targets and info and info[1] not in self.targets:
            hint += '\n' + self.t('目标语言不同，此库的术语和整句译文不会生效。',
                                  'The target language differs. Terms and phrases from this glossary will be ignored.')
        self.scene.setToolTip(hint)

    def show_matching(self):
        code = self.source_language.currentData()
        tags = {'auto': '.en、.eng、.orig', 'en': '.en、.eng', 'zh': '.orig'}.get(code, '.' + code)
        if hasattr(self, 'summary'):
            self.show_secondary()
            for task in self.items():
                if not task.data(1, RAW) or task.data(1, RAW) == '待处理':
                    self.scan_source(task)
                    self.render_task(task)
        self.source_language.setToolTip(self.t(f'自动匹配同名的 {tags} 原文字幕（SRT / ASS），再查内挂文本字幕，最后识别语音。',
                                 f'Match {tags.replace("、", ", ")} files first, then embedded text subtitles, then speech.'))

    def load_ai_models(self):
        provider = self.ai_cli.currentData()
        self.ai_model.setEnabled(provider != 'deepseek')
        self.model_refresh.setVisible(provider != 'deepseek')
        self.set_model_list(self.ai_models.get(provider, '') if provider != 'deepseek' else '')
        self.schedule_models()

    def schedule_models(self):
        self.model_delay.stop()
        provider = self.ai_cli.currentData()
        if self.more.isChecked() and self.targets and provider != 'deepseek' and provider not in self.model_lists:
            self.model_delay.start(150)

    def refresh_ai_models(self):
        provider = self.ai_cli.currentData()
        if provider == 'deepseek' or provider in self.model_queries or not self.targets:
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

    @property
    def two_lines(self):
        return len(self.language.selected) == 2 and ('source' not in self.language.selected or bool(self.targets))

    def show_secondary(self):
        self.schedule_models()
        self.show_glossary_hint()
        translating = bool(self.targets)
        self.dependencies.render()
        self.privacy.setVisible(translating)
        self.ai_label.setVisible(translating)
        self.ai_settings.setVisible(translating)
        for widget in self.secondary:
            widget.setVisible(self.two_lines)
        self.refresh()

    def show_format(self):
        styled = self.format.currentData() == 'ass'
        self.toggle.setVisible(styled)
        self.panel.setVisible(styled and self.toggle.isChecked())
        self.delivery.setToolTip(self.t('仅保留原画、全部原音轨和新字幕，不重新编码，不带原字幕轨', 'Copy video and all audio without re-encoding. Replace subtitles.') if self.delivery.currentData() == 'mkv'
                               else self.t('单独保存字幕，原视频保持不变', 'Save subtitles separately. Keep the original video unchanged.'))

    def options(self):
        scene = self.scene.currentData()
        values = {'source_language': self.source_language.currentData(),
                  'languages': ','.join(self.language.selected), 'format': self.format.currentData(),
                  'delivery': self.delivery.currentData(), 'ai_cli': self.ai_cli.currentData()}
        if self.targets and self.ai_model.currentText().strip():
            values['ai_model'] = self.ai_model.currentText().strip()
        if self.model.currentData():
            values['model_dir'] = self.model.currentData()
        if scene != 'general':
            values['library'] = scene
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
            pending = [dict(video=item.data(0, ROLE), **item.source_options())
                       for item in self.items() if not item.data(1, ROLE)]
            settings = self.options()
            settings.pop('ai_model', None)
            atomic_json(self.state, dict(settings, setup_seen=self.setup_seen, ai_models=self.ai_models, ui_language=self.ui_language.currentData(),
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
                self.update_targets(','.join(self.language.selected))
            self.save()
        return True

    def run_download(self, label, script, argument=None, progress=False):
        initial = label if progress else label + '\n' + self.t('正在获取文件信息…', 'Getting file sizes…')
        dialog = QProgressDialog(initial, self.t('取消', 'Cancel'), 0, 100 if progress else 0, self.guide or self)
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

    def fetch_model(self, name):
        label = self.t(f'正在从 Hugging Face 下载 {name}…', f'Downloading {name} from Hugging Face…')
        result = self.run_download(label, 'download_model.py', name)
        if result == 1:
            return download_folder(name)
        elif result == 2:
            QMessageBox.warning(self.guide or self, self.t('下载失败', 'Download failed'),
                                self.t('请检查网络和磁盘空间，或导入本地模型。', 'Check your connection and disk space, or import a local model.'))

    def download_model(self, name):
        if path := self.fetch_model(name):
            self.add_resource(self.model, path)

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
            QMessageBox.warning(self.guide or self, title, self.t(exc.zh, str(exc)))
            return
        except RuntimeError as exc:
            QMessageBox.warning(self.guide or self, title, str(exc))
            return
        except OSError:
            QMessageBox.warning(self.guide or self, title, self.t(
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

    def editable_task(self):
        selected = self.queue.selectedItems()
        if len(selected) == 1 and not selected[0].parent() and not selected[0].data(1, ROLE):
            return selected[0]

    def update_edit_actions(self):
        item = self.editable_task()
        selected = self.selected_task()
        index = self.queue.indexOfTopLevelItem(selected) if selected else -1
        self.up.setEnabled(index > 0)
        self.down.setEnabled(0 <= index < self.queue.topLevelItemCount() - 1)
        self.remove.setEnabled(bool(self.queue.selectedItems()))
        self.clear.setEnabled(bool(self.queue.topLevelItemCount()))
        self.set_source.setEnabled(item is not None)
        self.auto_source.setVisible(bool(item and item.manual is not None))

    def choose_english(self):
        item = self.editable_task()
        if item:
            name, _ = QFileDialog.getOpenFileName(self, self.t('选择原文字幕', 'Choose source subtitles'),
                str(Path(item.data(0, ROLE)).parent), self.t('原文字幕 (*.srt *.ass)', 'Source subtitles (*.srt *.ass)'))
            if name:
                self.assign_source(item, name)

    def reset_source(self):
        if item := self.editable_task():
            self.assign_source(item, None)

    def show_sources(self):
        if item := self.editable_task():
            self.scanner.request(item, priority=True)
            fill_source_menu(self, item)

    def assign_source(self, item, name):
        if self.current or self.waiting or item is not self.editable_task():
            return
        item.setData(2, ROLE, name)
        self.scan_source(item)
        item.setData(1, RAW, '待处理')
        item.setData(3, RAW, '')
        item.setText(4, '—')
        item.takeChildren()
        self.render_task(item)
        self.show_detail(item)
        self.show_secondary()
        self.save()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 905
        if self.queue.isColumnHidden(2) != compact:
            self.queue.setColumnHidden(2, compact)
            self.queue.setColumnWidth(0, 165 if compact else 215)
            self.queue.setColumnWidth(1, 90 if compact else 110)

    def dragEnterEvent(self, event):
        if not self.current and not self.waiting and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            self.highlight_drop(True)

    def highlight_drop(self, active):
        for widget in (self.empty, self.queue):
            widget.setProperty('hover', active)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def dragLeaveEvent(self, event):
        self.highlight_drop(False)

    def dropEvent(self, event):
        self.highlight_drop(False)
        if not self.current and not self.waiting:
            self.add([url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()])
            event.acceptProposedAction()

    def append(self, path, manual=None):
        item = VideoItem(path, manual)
        self.queue.addTopLevelItem(item)
        self.scan_source(item)
        self.render_task(item)

    def scan_source(self, item):
        if item.manual is None and match_source(item.video, self.source_language.currentData()):
            return
        if not isinstance(item.manual, str):
            self.scanner.request(item)

    def tracks_ready(self, item):
        if item.data(1, ROLE) or item is self.current:
            return
        self.render_task(item)
        if self.editable_task() is item:
            if self.set_source.menu().isVisible():
                fill_source_menu(self, item)
            if not self.waiting:
                self.show_detail(item)
        if type(item.manual) is int:
            self.show_secondary()

    def media_checked(self):
        if self.dependencies.worker.state() != QProcess.NotRunning:
            return
        if not self.dependencies.results.get('ffprobe'):
            for item in self.items():
                if item.probe_failed and not item.data(1, ROLE):
                    item.stamp = None
                    self.scan_source(item)
                    self.render_task(item)
        self.resume_start()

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
            self.detail.set_path('')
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
        self.scanner.shutdown()
        self.queue.clear()
        self.show_secondary()
        self.save()

    def remove_selected(self):
        for item in self.queue.selectedItems():
            if not item.parent():
                self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(item))
                self.scanner.discard(item)
        self.show_secondary()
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
        self.detail.set_path(text)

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
            summary = self.t(f'{len(items)} 个视频', f'{len(items)} video' if len(items) == 1 else f'{len(items)} videos')
        self.summary.setText(summary)
        self.output.setToolTip(self.output.text().strip() or self.t('留空保存在视频旁', 'Leave blank to save beside each video'))
        self.service_note.setText(self.ai_cli.currentText() + self.t(' · 可能发送字幕并消耗额度', ' · May send subtitles and use quota'))
        self.service_note.setVisible(bool(self.targets) and not self.current)
        idle = not self.current and not self.waiting
        self.controls.setEnabled(idle)
        self.quick_setup.setEnabled(idle)
        self.pick_video.setEnabled(idle)
        self.pick_folder.setEnabled(idle)
        self.queue_tools.setEnabled(idle and bool(items))
        self.update_edit_actions()
        self.start.setVisible(not self.current)
        self.empty.setVisible(not items)
        self.pause.setVisible(bool(self.current))
        self.open.setVisible(bool(done))
        self.bar.setVisible(bool(self.current))
        self.pause.setEnabled(bool(self.current) and not self.stopping)
        self.open.setEnabled(bool(items))
        blocked = self.dependencies.media_missing() and self.delivery.currentData() == 'mkv'
        checking = self.dependencies.worker.state() != QProcess.NotRunning
        missing_ai = bool(self.targets) and self.dependencies.results.get(self.ai_cli.currentData())
        self.setup_action.setVisible(done < len(items) and idle and not checking and bool(blocked or missing_ai))
        self.setup_action.setText(self.t('安装 FFmpeg', 'Set up FFmpeg') if blocked else
                                  self.t('配置翻译工具', 'Set up translation'))
        self.start.setEnabled(not self.current and done < len(items))
        self.start.setToolTip(self.t('请先安装 FFmpeg，或改用外挂字幕',
                                     'Install FFmpeg or choose sidecar output.') if blocked else '')
        resume = failed or self.stopping or self.restored
        self.start.setText(self.t('继续生成', 'Resume') if resume else self.t('开始生成', 'Start'))
        if self.waiting:
            self.start.setText(self.t('取消等待', 'Cancel start'))
        if not items:
            self.detail.set_path('')
            self.bar.setRange(0, 100)
            self.bar.setValue(0)

    def prepare(self):
        self.dependencies.scan()
        if not self.setup_seen:
            self.show_setup()

    def show_setup(self, *, task=False, speech=True):
        if self.current or self.guide:
            return
        if self.settings.isVisible():
            self.settings.accept()
        self.guide = SetupDialog(self, task=task, speech=speech)
        self.guide.finished.connect(self.setup_finished)
        self.guide.open()

    def setup_finished(self, result):
        start = self.guide.task and result == SetupDialog.Accepted
        recheck = not self.guide.speech and not self.guide.try_cache
        self.setup_seen = True
        self.guide = None
        self.save()
        if start:
            if recheck:
                self.start_queue()
            else:
                self.begin()

    def setup_tools(self):
        if self.delivery.currentData() == 'mkv' and self.dependencies.media_missing():
            self.show_setup(speech=False)
        else:
            self.dependencies.details()

    def resume_start(self):
        if self.waiting and not self.scanner.active and self.dependencies.worker.state() == QProcess.NotRunning:
            self.waiting = False
            self.show_note('')
            self.refresh()
            self.start_queue()

    def start_queue(self):
        if self.waiting:
            self.waiting = False
            self.show_note('')
            self.refresh()
            return
        pending = [item for item in self.items() if not item.data(1, ROLE)]
        if not pending or self.current or self.guide:
            return
        language = self.source_language.currentData()
        deps = self.dependencies
        media = self.delivery.currentData() == 'mkv'
        speech = scanning = False
        for item in pending:
            if not item.video.is_file():
                continue
            self.scan_source(item)
            source = item.source(language)
            if isinstance(source, Path):
                continue
            media = True
            if item.checking and item.manual != 'transcribe':
                scanning = True
            elif not source and type(item.manual) is not int:
                # Recheck after installing ffprobe before asking for a speech model.
                if item.manual == 'transcribe' or not (item.probe_failed and deps.results.get('ffprobe')):
                    speech = True
        if media and (scanning or deps.worker.state() != QProcess.NotRunning):
            self.waiting = True
            self.show_note(self.t('正在检查字幕来源…', 'Checking subtitle sources…'))
            self.refresh()
            return
        if media:
            need_model = speech and (not valid_model(self.model.currentData() or MODEL)
                                     or (deps.ggml and deps.results.get('whisper_cpp')))
            if need_model or deps.media_missing():
                self.show_setup(task=True, speech=speech)
                return
        self.begin()

    def begin(self):
        if self.current:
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
        if opts['format'] == 'ass' and self.two_lines and opts['en_font_size'] >= opts['font_size']:
            QMessageBox.warning(self, self.t('字号设置', 'Font size'), self.t('请在字幕样式中将第二行字号调至小于主字幕字号。', 'Choose a smaller font size for the second line.'))
            self.more.setChecked(True)
            self.toggle.setChecked(True)
            return
        if self.output.text().strip() and not Path(self.output.text().strip()).is_absolute():
            QMessageBox.warning(self, self.t('保存位置', 'Output folder'), self.t('请选择完整目录，或留空保存到各视频旁。', 'Choose an absolute path or leave blank to save next to each video.'))
            self.output.setFocus()
            return
        self.stopping = False
        self.restored = False
        self.pending = [item for item in self.items() if not item.data(1, ROLE)]
        self.job_options = opts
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
        options = dict(self.job_options, output=self.destination(item), **item.source_options())
        self.process.start(str(PYTHON), ['-u', str(APP / 'fast_subtitles.py'),
                                         *worker_args(item.data(0, ROLE), options)])

    def tick(self):
        if self.current:
            self.current.setText(2, clock_text(time.monotonic() - self.started))

    def report(self, stage, message):
        self.current.setData(1, RAW, stage)
        self.current.setData(3, RAW, message)
        self.render_task(self.current)
        if stage in ('失败', '已完成', '已跳过', '已暂停', '停止失败'):
            self.show_note(self.current.text(3))
        else:
            self.detail.set_path(self.current.text(1))

    def render_task(self, item):
        stage = item.data(1, RAW) or '待处理'
        item.setText(1, self.message('并行处理中' if ' + ' in stage else stage))
        item.setToolTip(1, self.message(stage))
        detail = self.message(item.data(3, RAW) or '')
        if stage == '待处理':
            source = item.source(self.source_language.currentData())
            if isinstance(source, Path):
                detail = (self.t('已指定 · ', 'Selected · ') if item.manual else
                          self.t('已匹配 · ', 'Matched · ')) + source.name
            elif isinstance(source, Track):
                detail = (self.t('已指定内挂 ', 'Selected track ') if item.manual is not None else
                          self.t('内挂 ', 'Embedded ')) + track_label(self, source)
            elif item.checking and item.manual != 'transcribe':
                detail = self.t('正在检测字幕…', 'Checking subtitles…')
            elif type(item.manual) is int:
                detail = self.t(f'内挂 #{item.manual} 不可用，请重选', f'Track #{item.manual} unavailable. Select another.')
            else:
                detail = self.t('本机语音识别', 'Local transcription')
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
        color = {'进行中': '#1f4d85', '完成': '#3e536f', '失败': '#ac3026'}.get(status, '#556477')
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
        elif code == 0 and status == QProcess.NormalExit and not self.current.data(3, ROLE):
            if self.current.data(1, RAW) != '失败':
                self.report('失败', '未收到成品路径，请重试。')
        elif code == 0 and status == QProcess.NormalExit:
            self.bar.setValue(100)
            self.current.setText(4, '100%')
            self.current.setData(1, ROLE, True)
            stage = '已跳过' if self.current.data(1, RAW) == '已跳过' else '已完成'
            message = self.current.data(3, RAW) or ''
            output = self.current.data(3, ROLE)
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
        self.waiting = False
        self.scanner.shutdown()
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
    QTimer.singleShot(0, window.prepare)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
