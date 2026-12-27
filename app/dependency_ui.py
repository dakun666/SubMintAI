"""Non-blocking desktop dependency checks and per-feature installation help."""
import json
import sys
import sysconfig
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QMessageBox, QPushButton

from ai_cli import PROVIDERS
from process_control import new_worker, stop_worker

SETUP_URLS = {
    'codex': 'https://developers.openai.com/codex/cli/',
    'claude': 'https://code.claude.com/docs/en/setup',
    'gemini': 'https://geminicli.com/docs/get-started/installation/',
    'cursor': 'https://prod.cursor.com/blog/cli',
    'opencode': 'https://opencode.ai/docs/',
    'deepseek': 'https://github.com/deepseek-ai/deepseek-harness',
}
TOOLS = {
    'ffmpeg': ('FFmpeg', 'https://ffmpeg.org/download.html'),
    'cuda': ('CUDA', 'https://github.com/SYSTRAN/faster-whisper#gpu'),
    **{key: (name, SETUP_URLS[key]) for key, name in PROVIDERS.items()},
}
CHECKS = set(TOOLS) | {'ffprobe'}
INSTALL_FFMPEG, INSTALL_CUDA = 2, 3


class Dependencies(QPushButton):
    def __init__(self, window, python):
        super().__init__(window)
        self.owner = window
        self.python = str(python)
        self.results = {}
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

    def error(self, error):
        if error == QProcess.FailedToStart:
            self.finished(-1)

    def finished(self, code, *_):
        self.timeout.stop()
        try:
            data = json.loads(bytes(self.worker.readAllStandardOutput()))
            if code or not isinstance(data, dict) or set(data) != CHECKS:
                raise ValueError()
            if any(data[key] not in ('', 'missing', 'broken') for key in ('ffmpeg', 'ffprobe')):
                raise ValueError()
        except ValueError:
            data = dict.fromkeys(CHECKS, 'broken')
        self.apply(data)

    def apply(self, data):
        self.results = data
        w = self.owner
        item = w.delivery.model().item(w.delivery.findData('mkv'))
        item.setEnabled(not self.media_missing())
        env = w.process.processEnvironment()
        if sys.platform == 'darwin' or data.get('cuda'):
            env.insert('SUBMINT_CPU_ONLY', '1')
        else:
            env.remove('SUBMINT_CPU_ONLY')
        w.process.setProcessEnvironment(env)
        self.render()
        w.refresh()

    def media_missing(self):
        return bool(self.results.get('ffmpeg') or self.results.get('ffprobe'))

    def render(self):
        t = self.owner.t
        busy = self.worker.state() != QProcess.NotRunning
        self.setEnabled(not busy)
        selected = self.owner.ai_cli.currentData()
        count = sum((self.media_missing(), sys.platform != 'darwin' and bool(self.results.get('cuda')),
                     bool(self.results.get(selected))))
        if busy:
            text = t('检测环境中…', 'Checking…')
        elif count:
            text = t(f'环境检测 · {count} 项不可用', f'Dependencies · {count} unavailable')
        else:
            text = t('环境检测', 'Dependencies') if not self.results else t('环境正常', 'Selected tools ready')
        self.setText(text)
        self.setStyleSheet('color: #a34208; border-color: #c97d30' if count else '')
        self.setToolTip(t('查看组件状态与安装说明', 'View status and installation help'))

    def details(self):
        w = self.owner
        t = w.t
        dialog = QDialog(w)
        dialog.setWindowTitle(t('环境检测与安装', 'Dependencies and setup'))
        grid = QGridLayout(dialog)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        windows_x64 = sysconfig.get_platform() == 'win-amd64'
        for i, (key, (name, url)) in enumerate(TOOLS.items()):
            if key == 'cuda' and sys.platform == 'darwin':
                grid.addWidget(QLabel(t('语音识别', 'Transcription')), i, 0)
                grid.addWidget(QLabel('CPU'), i, 1)
                continue
            reason = self.results.get(key)
            status = {'': t('可用', 'Ready'), 'missing': t('未安装', 'Missing'),
                      'runtime': t('运行库不可用', 'Runtime unavailable'),
                      'no_gpu': t('无可用显卡', 'No compatible GPU')}.get(reason, t('检测失败', 'Check failed'))
            if key == 'ffmpeg' and self.media_missing():
                reason = 'unavailable'
                status = t('需安装或修复', 'Install or repair')
            if key == 'cuda' and reason == '':
                status = t('可用，无需下载', 'Ready, no download needed')
            label = QLabel(status)
            label.setStyleSheet('color: #a34208' if reason else 'color: #126043')
            if key == w.ai_cli.currentData():
                name += t('（已选）', ' (selected)')
            grid.addWidget(QLabel(name), i, 0)
            grid.addWidget(label, i, 1)
            link = QLabel(f'<a href="{url}">'+t('安装说明', 'Setup guide')+'</a>')
            link.setOpenExternalLinks(True)
            grid.addWidget(link, i, 2)
        notes = [t('提取音频和内挂 MKV 需要 FFmpeg。已有原文字幕仍可导出外挂文件。',
                   'FFmpeg is needed for audio extraction and MKV output. Existing subtitles can still be exported.')]
        if sys.platform == 'darwin':
            notes.append(t('可通过 Homebrew 运行 brew install ffmpeg。macOS 使用 CPU 识别语音。',
                           'Install FFmpeg with Homebrew using brew install ffmpeg. macOS uses the CPU for transcription.'))
        elif sys.platform.startswith('linux'):
            notes.append(t('请用发行版的软件包管理器安装 FFmpeg，并确保命令可通过 PATH 找到。',
                           'Install FFmpeg with your distribution’s package manager and make sure it is on PATH.'))
        if sys.platform != 'darwin':
            notes.append(t('GPU 加速需要兼容的 NVIDIA 驱动、CUDA 12 的 cuBLAS 和 cuDNN 9。不可用时自动使用 CPU。',
                           'GPU acceleration needs an NVIDIA driver, cuBLAS for CUDA 12 and cuDNN 9. Otherwise CPU is used.'))
        notes.append(t('翻译和校对只需安装并配置所选的 AI 命令行工具。仅检查命令是否存在，不验证账号或额度。',
                       'Install and configure the selected AI CLI for translation and review. Only command availability is checked.'))
        notes.append(t('修改系统环境变量后请重启程序。其他安装完成后可重新检测。',
                       'Restart after changing environment variables. Otherwise, recheck after installation.'))
        note = QLabel('\n'.join('• ' + text for text in notes))
        note.setWordWrap(True)
        note.setMinimumWidth(440)
        grid.addWidget(note, len(TOOLS), 0, 1, 3)
        if windows_x64 and self.media_missing():
            install = QPushButton(t('下载安装 FFmpeg', 'Download and install FFmpeg'))
            install.setEnabled(w.current is None)
            install.setAutoDefault(False)
            install.clicked.connect(lambda: dialog.done(INSTALL_FFMPEG))
            grid.addWidget(install, len(TOOLS) + 1, 0)
        if windows_x64 and self.results.get('cuda') == 'runtime':
            download = QPushButton(t('下载 GPU 运行库…', 'Download GPU libraries…'))
            download.setEnabled(w.current is None)
            download.setAutoDefault(False)
            download.clicked.connect(lambda: dialog.done(INSTALL_CUDA))
            grid.addWidget(download, len(TOOLS) + 1, 1)
        retry = QPushButton(t('重新检测', 'Recheck'))
        retry.clicked.connect(dialog.accept)
        grid.addWidget(retry, len(TOOLS) + 1, 2)
        result = dialog.exec()
        if result == QDialog.Accepted:
            self.scan()
        elif result == INSTALL_FFMPEG and w.current is None and self.media_missing():
            w.download_ffmpeg()
        elif result == INSTALL_CUDA and w.current is None and self.results.get('cuda') == 'runtime':
            confirm = QMessageBox(QMessageBox.Question, t('下载 GPU 运行库', 'Download GPU libraries'), t(
                '将从 PyPI 下载 NVIDIA 运行库并安装到 .submint/cuda-runtime。下载量约 1.13 GB，至少需要 3 GB 可用空间。',
                'Download NVIDIA libraries from PyPI into .submint/cuda-runtime? The download is about 1.13 GB '
                'and requires at least 3 GB of free space.'),
                QMessageBox.Yes | QMessageBox.No, w)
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
