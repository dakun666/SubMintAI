"""Stop SubMintAI workers and the commands running in their process trees."""
import os
import signal
import subprocess
import sys


def taskkill_command(pid):
    exe = os.path.join(os.environ['SystemRoot'], 'System32', 'taskkill.exe')
    return [exe, '/PID', str(pid), '/T', '/F']


def terminate_tree(pid: int) -> bool:
    """Only call for a worker started in its own session on POSIX."""
    if type(pid) is not int or pid <= 1 or pid == os.getpid():
        return False
    try:
        if sys.platform == 'win32':
            result = subprocess.run(taskkill_command(pid), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            return result.returncode == 0
        if pid == os.getpgrp():
            return False
        os.killpg(pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return True
    except (OSError, subprocess.TimeoutExpired):
        return False


def new_worker(parent):
    # CLI callers of terminate_tree do not need PySide6.
    from PySide6.QtCore import QProcess
    worker = QProcess(parent)
    if sys.platform != 'win32':
        worker.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
    return worker


def stop_worker(worker):
    """Stop a background check or download before releasing its files."""
    from PySide6.QtCore import QProcess
    if worker.state() == QProcess.Starting:
        worker.waitForStarted(1000)
    if worker.state() != QProcess.NotRunning:
        if not terminate_tree(worker.processId()):
            worker.kill()
        worker.waitForFinished(1500)
