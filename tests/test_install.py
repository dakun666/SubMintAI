"""Run the installer offline in a disposable checkout."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class InstallerTest(unittest.TestCase):
    def test_wrong_release_target_fails_before_creating_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(ROOT / "install.py", root / "install.py")
            (root / "PLATFORM.txt").write_text("wrong-platform", encoding="ascii")
            result = subprocess.run([sys.executable, root / "install.py"], cwd=tmp, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"wrong-platform", result.stderr)
            self.assertFalse((root / ".submint").exists())

    def test_foreign_environment_is_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(ROOT / "install.py", root / "install.py")
            env = root / ".submint"
            foreign = env / ("bin" if os.name == "nt" else "Scripts")
            foreign.mkdir(parents=True)
            result = subprocess.run([sys.executable, root / "install.py"], cwd=tmp, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Incompatible .submint", result.stderr)
            self.assertEqual(list(env.iterdir()), [foreign])

    def test_launch_from_another_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "SubMint AI"
            (root / "app").mkdir(parents=True)
            for name in ("install.py", "install.cmd", "install.sh"):
                shutil.copyfile(ROOT / name, root / name)
            (root / "app/submint.py").write_text(
                "from pathlib import Path\nimport sys\n"
                "print(Path(sys.argv[1]).read_text(), sys.argv[2])\n", encoding="utf8")
            (Path(tmp) / "sample file").write_text("ok", encoding="utf8")
            (root / "requirements-cli.txt").write_text("", encoding="utf8")
            (root / "requirements.txt").write_text("unused-missing-package\n", encoding="utf8")
            env = dict(os.environ, UV_OFFLINE="1", PIP_NO_INDEX="1", UV_PYTHON_DOWNLOADS="never")
            def run(*args):
                result = subprocess.run(args, cwd=tmp, env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout.strip()

            run(sys.executable, root / "install.py", "--cli-only")
            (root / "requirements.txt").write_text("-r requirements-cli.txt\n", encoding="utf8")
            if os.name == "nt":
                run(root / "install.cmd")
                launcher = root / ".submint/Scripts/submint.cmd"
            else:
                run("bash", root / "install.sh")
                launcher = root / ".submint/bin/submint"
            self.assertEqual(run(launcher, "sample file", "--help"), "ok --help")
