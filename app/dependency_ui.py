"""Non-blocking desktop dependency checks and per-feature installation help."""
import json
import os
import platform
import sys
import sysconfig
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QMessageBox, QPushButton

from ai_cli import PROVIDERS
from process_control import new_worker, stop_worker
from subtitle_library import ggml_model

SETUP_URLS = {
    'codex': 'https://developers.openai.com/codex/cli/',
    'claude': 'https://code.claude.com/docs/en/setup',
    'gemini': 'https://geminicli.com/docs/get-started/installation/',
    'cursor': 'https://prod.cursor.com/blog/cli',
    'opencode': 'https://opencode.ai/docs/',
    'deepseek': 'https://github.com/deepseek-ai/deepseek-harness',
}
TOOLS = {
    'ffmpeg': ('FFmpeg + ffprobe', 'https://ffmpeg.org/download.html'),
    'cuda': ('CUDA', 'https://github.com/SYSTRAN/faster-whisper#gpu'),
    'whisper_cpp': ('whisper.cpp', 'https://github.com/ggml-org/whisper.cpp'),
    **{key: (name, SETUP_URLS[key]) for key, name in PROVIDERS.items()},
}
CHECKS = set(TOOLS) | {'ffprobe'}
INSTALL_FFMPEG, INSTALL_CUDA, INSTALL_CPP = 2, 3, 4


class Dependencies(QPushButton):
    changed = Signal()

    def __init__(self, window, python):
        super().__init__(window)
        self.owner = window
        self.python = str(python)
        self.results = {}
        self.gpus = []
        self.ggml = False
        self.worker = new_worker(self)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(self.error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.shutdown)
        self.clicked.connect(self.details)

    def scan(self):
        if self.worker.state() != QProcess.NotRunning:
            return
        self.timeout.start(20000)
        self.worker.start(self.python, ['-B', str(Path(__file__).with_name('dependency_check.py'))])
        self.render()
        self.owner.refresh()
        self.changed.emit()

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.finished(-1)

    def finished(self, code, *_):
        self.timeout.stop()
        try:
            data = json.loads(bytes(self.worker.readAllStandardOutput()))
            if code or not isinstance(data, dict) or set(data) - {'gpus'} != CHECKS:
                raise ValueError()
            if any(data[key] not in ('', 'missing', 'broken') for key in ('ffmpeg', 'ffprobe', 'whisper_cpp')):
                raise ValueError()
        except ValueError:
            data = dict.fromkeys(CHECKS, 'broken')
        self.apply(data)

    def apply(self, data):
        self.results = data
        gpus = data.get('gpus', [])
        self.gpus = [key for key in ('nvidia', 'amd', 'apple') if key in gpus] if isinstance(gpus, list) else []
        self.model_changed()
        self.owner.refresh()
        self.changed.emit()

    def model_changed(self):
        w = self.owner
        try:
            self.ggml = bool(ggml_model(w.model.currentData()))
        except (OSError, ValueError):
            self.ggml = False
        env = w.process.processEnvironment()
        # A missing NVIDIA runtime says nothing about Metal or Vulkan.
        if os.getenv('SUBMINT_CPU_ONLY') == '1' or (not self.ggml and (sys.platform == 'darwin' or self.results.get('cuda'))):
            env.insert('SUBMINT_CPU_ONLY', '1')
        else:
            env.remove('SUBMINT_CPU_ONLY')
        w.process.setProcessEnvironment(env)
        self.render()

    def media_missing(self):
        return bool(self.results.get('ffmpeg') or self.results.get('ffprobe'))

    def show_cuda(self):
        return sys.platform != 'darwin' and (not self.gpus or 'nvidia' in self.gpus)

    def render(self):
        t = self.owner.t
        busy = self.worker.state() != QProcess.NotRunning
        self.setEnabled(not busy)
        selected = self.owner.ai_cli.currentData()
        self.owner.show_model_hints(self.gpus)
        count = sum((self.media_missing(), self.ggml and bool(self.results.get('whisper_cpp')),
                     bool(self.owner.targets) and bool(self.results.get(selected))))
        if busy:
            text = t('检测环境中…', 'Checking…')
        elif count:
            text = t(f'环境检测 · {count} 项不可用', f'Dependencies · {count} unavailable')
        else:
            text = t('环境检测', 'Dependencies')
        self.setText(text)
        self.setStyleSheet('color: #a34208; border-color: #c97d30' if count else '')
        self.setToolTip(t('查看组件状态与安装说明', 'View status and installation help'))

    def details(self):
        w = self.owner
        t = w.t
        parent = w.guide or w
        dialog = QDialog(parent)
        dialog.setWindowTitle(t('环境检测与安装', 'Dependencies and setup'))
        grid = QGridLayout(dialog)
        grid.setContentsMargins(22, 20, 22, 20)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        windows_x64 = sysconfig.get_platform() == 'win-amd64'
        machine = platform.machine().lower()
        metal = sys.platform == 'darwin' and machine == 'arm64'
        vulkan = windows_x64 or (sys.platform.startswith('linux') and machine in ('x86_64', 'amd64'))
        build_cpp = metal or (vulkan and (not self.gpus or self.ggml or w.guide is not None or 'amd' in self.gpus))
        cmake = '<a href="https://cmake.org/download/">CMake 3.24+</a>'
        if metal:
            tools = '<a href="https://developer.apple.com/documentation/xcode/installing-the-command-line-tools">Xcode Command Line Tools</a>'
        else:
            compiler = ('<a href="https://visualstudio.microsoft.com/visual-cpp-build-tools/">Visual Studio C++</a>'
                        if windows_x64 else 'build-essential')
            tools = compiler + ', <a href="https://vulkan.lunarg.com/sdk/home">Vulkan SDK</a> (glslc, SPIRV-Headers)'
            tools += t(' 和支持 Vulkan 的驱动', ' and a Vulkan driver')
        acceleration = t('实际加速方式见任务中的语音识别步骤。', 'Check the transcription step for the actual GPU backend.')
        selected = w.ai_cli.currentData()
        translating = bool(w.targets)
        for i, (key, (name, url)) in enumerate(TOOLS.items()):
            if key == 'cuda' and not self.show_cuda():
                grid.addWidget(QLabel('faster-whisper'), i, 0)
                grid.addWidget(QLabel('CPU'), i, 1)
                continue
            reason = self.results.get(key)
            status = {'': t('可用', 'Ready'), 'missing': t('未安装', 'Missing'),
                      'runtime': t('运行库不可用', 'Runtime unavailable'),
                      'no_gpu': t('无可用显卡', 'No compatible GPU')}.get(reason, t('检测失败', 'Check failed'))
            if key == 'ffmpeg' and self.media_missing():
                reason = 'unavailable'
                status = t('需安装或修复', 'Install or repair')
            if key == 'whisper_cpp':
                if self.ggml:
                    name += t('（已选）', ' (selected)')
                status = {'': t('命令可用', 'CLI ready'), 'missing': t('未安装', 'Missing')}.get(
                    reason, t('命令不可用', 'CLI unavailable'))
            if key in PROVIDERS and reason == '':
                status = t('已找到命令', 'Command found')
            label = QLabel(status)
            if key == 'cuda':
                hint = t('CUDA 需要 NVIDIA 驱动、cuBLAS 12 和 cuDNN 9。', 'CUDA needs an NVIDIA driver, cuBLAS 12 and cuDNN 9. ')
                label.setToolTip(status + '\n' + hint + acceleration)
                if reason:
                    label.setText(t('暂用 CPU', 'CPU fallback'))
            elif key == 'whisper_cpp':
                label.setToolTip(acceleration)
            elif key in PROVIDERS:
                label.setToolTip(t('仅检测命令，登录和额度请在工具中确认。', 'Command check only. Verify sign-in and quota in the tool.'))
            if key == selected:
                name += t('（已选）', ' (selected)')
            required = key == 'ffmpeg' or (key == 'whisper_cpp' and self.ggml) or (key == selected and translating)
            label.setObjectName('ready' if not reason else 'warning' if required else 'hint')
            grid.addWidget(QLabel(name), i, 0)
            grid.addWidget(label, i, 1)
            if key == 'whisper_cpp' and reason and build_cpp:
                api = 'Metal' if metal else 'Vulkan'
                install = QPushButton(t(f'编译 {api} 版', f'Build for {api}'))
                install.setEnabled(w.current is None)
                install.setAutoDefault(False)
                install.setToolTip(f'{cmake}, {tools}')
                install.clicked.connect(lambda: dialog.done(INSTALL_CPP))
                grid.addWidget(install, i, 2)
                continue
            link = QLabel(f'<a style="color:#006d5b" href="{url}">' + t('安装说明', 'Setup guide') + '</a>')
            link.setTextInteractionFlags(Qt.TextBrowserInteraction)
            link.setOpenExternalLinks(True)
            grid.addWidget(link, i, 2)
        help_text = t('修改 PATH 后请重启应用。', 'Restart after changing PATH.')
        if self.media_missing() and not windows_x64:
            command = ('brew install ffmpeg' if sys.platform == 'darwin' else
                       t('使用系统包管理器安装，例如 apt install ffmpeg', 'Use your package manager, e.g. apt install ffmpeg'))
            help_text = command + '\n' + help_text
        note = QLabel(help_text)
        note.setObjectName('hint')
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        note.setWordWrap(True)
        note.setMinimumWidth(500)
        grid.addWidget(note, len(TOOLS), 0, 1, 3)
        if windows_x64 and self.media_missing():
            install = QPushButton(t('下载安装 FFmpeg', 'Download and install FFmpeg'))
            install.setEnabled(w.current is None)
            install.setAutoDefault(False)
            install.clicked.connect(lambda: dialog.done(INSTALL_FFMPEG))
            grid.addWidget(install, len(TOOLS) + 1, 0)
        if windows_x64 and self.show_cuda() and self.results.get('cuda') == 'runtime':
            download = QPushButton(t('下载 NVIDIA 运行库…', 'Download NVIDIA libraries…'))
            download.setEnabled(w.current is None)
            download.setAutoDefault(False)
            download.clicked.connect(lambda: dialog.done(INSTALL_CUDA))
            grid.addWidget(download, len(TOOLS) + 1, 1)
        retry = QPushButton(t('重新检测', 'Recheck'))
        retry.setDefault(True)
        retry.clicked.connect(dialog.accept)
        grid.addWidget(retry, len(TOOLS) + 1, 2)
        result = dialog.exec()
        dialog.deleteLater()
        if result == QDialog.Accepted:
            self.scan()
        elif result == INSTALL_CPP and w.current is None:
            question = t(f'下载并在本机编译 whisper.cpp？需要 {cmake}、{tools} 和至少 2 GB 可用空间，可能耗时几分钟。',
                         f'Download and build whisper.cpp locally? This needs {cmake}, {tools} and at least 2 GB of free space. It may take several minutes.')
            if QMessageBox.question(parent, 'whisper.cpp', question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                w.install_whisper_cpp()
        elif result == INSTALL_FFMPEG and w.current is None and self.media_missing():
            w.download_ffmpeg()
        elif result == INSTALL_CUDA and w.current is None and self.results.get('cuda') == 'runtime':
            confirm = QMessageBox(QMessageBox.Question, t('下载 GPU 运行库', 'Download GPU libraries'), t(
                '将从 PyPI 下载 NVIDIA 运行库并安装到 .submint/cuda-runtime。下载量约 1.13 GB，至少需要 3 GB 可用空间。',
                'Download NVIDIA libraries from PyPI into .submint/cuda-runtime? The download is about 1.13 GB '
                'and requires at least 3 GB of free space.'),
                QMessageBox.Yes | QMessageBox.No, parent)
            packages = ('nvidia-cuda-runtime-cu12', 'nvidia-cublas-cu12', 'nvidia-cudnn-cu12')
            confirm.setInformativeText(t('请阅读并同意以下软件包的 NVIDIA 许可条款。',
                                         'Please review and accept the NVIDIA license terms for these packages.')
                                       + ''.join(f'<br><a href="https://pypi.org/project/{p}/">{p}</a>' for p in packages))
            confirm.button(QMessageBox.Yes).setText(t('同意并下载', 'Agree and download'))
            confirm.button(QMessageBox.No).setText(t('取消', 'Cancel'))
            confirm.setDefaultButton(QMessageBox.No)
            if confirm.exec() == QMessageBox.Yes and w.current is None:
                w.download_cuda()

    def shutdown(self):
        stop_worker(self.worker)
