import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import process_control as control


class ProcessControl(unittest.TestCase):
    def test_rejects_unsafe_targets(self):
        for pid in (0, -1, 1, os.getpid()):
            self.assertFalse(control.terminate_tree(pid))

    def test_posix_kill_targets_another_process_group(self):
        with patch.object(control, 'sys', platform='darwin'), \
                patch.object(os, 'getpgrp', return_value=100, create=True), \
                patch.object(os, 'killpg', create=True) as kill, patch.object(control.signal, 'SIGKILL', 9, create=True):
            self.assertFalse(control.terminate_tree(100))
            self.assertTrue(control.terminate_tree(200))
            kill.assert_called_once_with(200, 9)
            kill.side_effect = PermissionError()
            self.assertFalse(control.terminate_tree(200))

    def test_stops_real_worker_and_grandchild(self):
        # The pipe reaches EOF only after both processes close their copies.
        child = "import time; print('ready', flush=True); time.sleep(10)"
        parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
        with subprocess.Popen([sys.executable, '-c', parent], stdout=subprocess.PIPE,
                              start_new_session=os.name == 'posix') as worker:
            self.assertEqual(worker.stdout.readline().strip(), b'ready')
            self.assertTrue(control.terminate_tree(worker.pid))
            worker.communicate(timeout=4)
            self.assertNotEqual(worker.returncode, 0)
