"""Non-blocking desktop dependency checks and per-feature installation help."""
import json
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QPushButton

from ai_cli import PROVIDERS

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
    'ffprobe': ('ffprobe', 'https://ffmpeg.org/download.html'),
    'cuda': ('CUDA', 'https://github.com/SYSTRAN/faster-whisper#gpu'),
    **{key: (name, SETUP_URLS[key]) for key, name in PROVIDERS.items()},
}


class Dependencies(QPushButton):
    def __init__(self, window, python):
        super().__init__(window)
        self.owner = window
        self.python = str(python)
        self.results = {}
        self.worker = QProcess(self)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(self.error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.worker.kill)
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
            if code or not isinstance(data, dict) or set(data) != set(TOOLS):
                raise ValueError()
        except ValueError:
            data = dict.fromkeys(TOOLS, 'broken')
        self.apply(data)

    def apply(self, data):
        self.results = data
        w = self.owner
        item = w.delivery.model().item(w.delivery.findData('mkv'))
        item.setEnabled(not self.media_missing())
        env = w.process.processEnvironment()
        if data.get('cuda'):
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
        count = sum(bool(reason) for key, reason in self.results.items() if key not in PROVIDERS or key == selected)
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
        for i, (key, (name, url)) in enumerate(TOOLS.items()):
            reason = self.results.get(key)
            status = {'': t('可用', 'Ready'), 'missing': t('未安装', 'Missing'),
                      'runtime': t('运行库不可用', 'Runtime unavailable'),
                      'no_gpu': t('无可用显卡', 'No compatible GPU')}.get(reason, t('检测失败', 'Check failed'))
            label = QLabel(status)
            label.setStyleSheet('color: #a34208' if reason else 'color: #126043')
            if key == w.ai_cli.currentData():
                name += t('（已选）', ' (selected)')
            grid.addWidget(QLabel(name), i, 0)
            grid.addWidget(label, i, 1)
            link = QLabel(f'<a href="{url}">'+t('安装说明', 'Setup guide')+'</a>')
            link.setOpenExternalLinks(True)
            grid.addWidget(link, i, 2)
        note = QLabel(t(
            '• 提取音频和内挂 MKV 需要 FFmpeg 与 ffprobe。请将两个程序放入 PATH。已有原文字幕仍可导出外挂文件。\n'
            '• GPU 加速需要兼容的 NVIDIA 驱动、CUDA 12 的 cuBLAS 和 cuDNN 9。不可用时自动使用 CPU。\n'
            '• 翻译和校对只需安装并配置所选的 AI 命令行工具。仅检查命令是否存在，不验证账号或额度。\n'
            '• 修改系统环境变量后请重启程序。其他安装完成后可重新检测。',
            '• Add FFmpeg and ffprobe to PATH for audio extraction and MKV output. Existing subtitles can still be exported.\n'
            '• GPU acceleration needs an NVIDIA driver, cuBLAS for CUDA 12 and cuDNN 9. Otherwise CPU is used.\n'
            '• Install and configure the selected AI CLI for translation and review. Only command availability is checked.\n'
            '• Restart after changing environment variables. Otherwise, recheck after installation.'))
        note.setWordWrap(True)
        note.setMinimumWidth(440)
        grid.addWidget(note, len(TOOLS), 0, 1, 3)
        retry = QPushButton(t('重新检测', 'Recheck'))
        retry.clicked.connect(dialog.accept)
        grid.addWidget(retry, len(TOOLS) + 1, 2)
        if dialog.exec() == QDialog.Accepted:
            self.scan()

    def shutdown(self):
        if self.worker.state() != QProcess.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished(1500)
