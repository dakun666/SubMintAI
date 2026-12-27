import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.package_release import COMMON, TARGETS, UNIX, WINDOWS, build


class ReleaseTest(unittest.TestCase):
    def test_only_selected_git_tree_and_launchers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

            git("init", "-q")
            (root / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="ascii")
            for name in (*COMMON, *UNIX, *WINDOWS, "app/submint.py", "app/subtitle_gui.py",
                         "app/local.json", "app/nested/private.py", "secrets.txt"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"public\n")
            git("add", ".")
            tree = git("write-tree")
            (root / "app/submint.py").write_bytes(b"modified")
            (root / "app/untracked.py").write_bytes(b"private")
            paths = list(build(root, tree, "v0.1.0", root / "dist"))
            self.assertEqual(len(paths), 4)
            prefix = "SubMintAI-0.1.0/"
            for target, path in zip(TARGETS, paths):
                with self.subTest(target=target):
                    if target.startswith("linux"):
                        with tarfile.open(path) as archive:
                            files = {f.name: archive.extractfile(f).read() for f in archive}
                            self.assertTrue(archive.getmember(prefix + "install.sh").mode & 0o111)
                    else:
                        with zipfile.ZipFile(path) as archive:
                            files = {name: archive.read(name) for name in archive.namelist()}
                            if target.startswith("macos"):
                                self.assertTrue(archive.getinfo(prefix + "install.command").external_attr >> 16 & 0o111)
                            else:
                                self.assertIn(prefix + "安装.cmd", files)
                    self.assertEqual(files[prefix + "app/submint.py"], b"public\n")
                    self.assertEqual(files[prefix + "PLATFORM.txt"].decode().strip(), target)
                    self.assertFalse(any(key.endswith(("private.py", "local.json", "secrets.txt", "untracked.py"))
                                         for key in files))
                    for item in WINDOWS if target.startswith("windows") else UNIX:
                        self.assertIn(prefix + item, files)
