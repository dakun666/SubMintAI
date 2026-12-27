"""Build four portable setup archives from a Git tree, never the working directory."""
import argparse
import gzip
import io
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("windows-x64", "macos-x64", "macos-arm64", "linux-x86_64")
COMMON = ("README.md", "README.zh-CN.md", "LICENSE", "requirements.txt", "skills/submint/SKILL.md",
          "requirements-cli.txt", "install.py", "app/SubMintAI.ico", "app/chevron.svg", "app/check.svg", "app/subtitle_policy.toml")
WINDOWS = ("install.cmd", "scripts/bootstrap.ps1")
UNIX = ("install.sh", "scripts/bootstrap.sh")


def files_at(root, ref):
    tree = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{tree}"], cwd=root, text=True).strip()
    archive = subprocess.check_output(
        ["git", "archive", "--format=tar", tree, *COMMON, *WINDOWS, *UNIX, "app/*.py"], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        files = {f.name: tar.extractfile(f).read() for f in tar if f.isfile() and
                 (f.name in COMMON + WINDOWS + UNIX or re.fullmatch(r"app/[A-Za-z0-9_]+\.py", f.name))}
    for name in (*COMMON, *WINDOWS, *UNIX, "app/submint.py", "app/subtitle_gui.py"):
        if not files.get(name):
            raise ValueError(f"Missing release file: {name}")
    return files


def for_target(files, target):
    skip = UNIX if target == "windows-x64" else WINDOWS
    result = {name: data for name, data in files.items() if name not in skip}
    result["PLATFORM.txt"] = (target + "\n").encode()
    if target == "windows-x64":
        result["安装.cmd"] = (b'@echo off\r\ncall "%~dp0install.cmd" %*\r\n'
                              b'set "rc=%errorlevel%"\r\npause\r\nexit /b %rc%\r\n')
        result["Start-GUI.cmd"] = b'@echo off\r\n"%~dp0.submint\\Scripts\\submint.cmd" gui\r\n'
    elif target.startswith("macos-"):
        result["install.command"] = b'#!/bin/sh\nexec bash "$(dirname "$0")/install.sh" "$@"\n'
        result["Start-GUI.command"] = b'#!/bin/sh\nexec "$(dirname "$0")/.submint/bin/submint" gui\n'
    return result


def build(root, ref, version, output):
    version = version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a version such as 0.1.0")
    prefix = f"SubMintAI-{version}"
    files = files_at(root, ref)
    output.mkdir(parents=True, exist_ok=True)
    for target in TARGETS:
        contents = for_target(files, target)
        linux = target.startswith("linux-")
        path = output / (f"{prefix}-{target}" + (".tar.gz" if linux else ".zip"))
        if linux:
            with gzip.GzipFile(path, "wb", mtime=0) as gz, tarfile.open(fileobj=gz, mode="w") as tar:
                for name, data in contents.items():
                    member = tarfile.TarInfo(f"{prefix}/{name}")
                    member.mode = 0o755 if name.endswith(".sh") else 0o644
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
        else:
            with zipfile.ZipFile(path, "w") as archive:
                for name, data in contents.items():
                    entry = zipfile.ZipInfo(f"{prefix}/{name}")
                    entry.create_system = 3
                    entry.external_attr = (0o100755 if name.endswith((".command", ".sh")) else 0o100644) << 16
                    archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
        yield path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    for filename in build(ROOT, args.ref, args.version, args.output):
        print(filename)
