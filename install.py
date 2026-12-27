"""Install SubMintAI in the repository's own virtual environment."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig


ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
SUPPORTED = ((3, 10), (3, 11), (3, 12))


def check_target():
    tag = ROOT / "PLATFORM.txt"
    if not tag.is_file():
        return
    target = tag.read_text(encoding="ascii").strip()
    machine = platform.machine().lower()
    if WINDOWS:
        expected = "windows-x64" if sysconfig.get_platform() == "win-amd64" else None
    elif sys.platform == "darwin":
        expected = {"x86_64": "macos-x64", "arm64": "macos-arm64"}.get(machine)
    else:
        expected = f"{sys.platform}-{machine}"
    if target != expected or sys.maxsize <= 2**32:
        raise SystemExit(f"This package requires a native 64-bit {target} Python interpreter.")


def install(cli_only):
    check_target()
    env = ROOT / ".submint"
    scripts = env / ("Scripts" if WINDOWS else "bin")
    python = scripts / ("python.exe" if WINDOWS else "python")
    requirements = ROOT / ("requirements-cli.txt" if cli_only else "requirements.txt")
    marker = env / "submint-platform"
    host = f"{sys.platform}-{platform.machine()}"
    foreign = env / ("bin" if WINDOWS else "Scripts")
    if (foreign.is_dir() or (marker.exists() and marker.read_text() != host)
            or ((env / "pyvenv.cfg").exists() and not python.is_file())):
        raise SystemExit("Incompatible .submint environment. Use a separate checkout for each platform.")
    uv = env / "bootstrap" / ("uv.exe" if WINDOWS else "uv")
    if not uv.is_file():
        uv = shutil.which("uv")
    if not python.is_file():
        if sys.version_info[:2] not in SUPPORTED:
            raise SystemExit("Use Python 3.10-3.12, or run install.cmd / bash install.sh.")
        args = ["--without-pip"] if uv else []
        subprocess.run([sys.executable, "-B", "-m", "venv", *args, env], check=True)
    # Never let an unrelated interpreter install into a global environment.
    check = ("import os,sys; sys.exit(0 if sys.prefix != sys.base_prefix and "
             "os.path.samefile(sys.prefix,sys.argv[1]) and sys.version_info[:2] in "
             f"{SUPPORTED} else 'Expected a Python 3.10-3.12 virtual environment in .submint')")
    subprocess.run([python, "-I", "-c", check, env], check=True)
    marker.write_text(host)
    if uv:
        installer = [uv, "pip", "install", "--python", python]
    else:
        installer = [python, "-I", "-m", "pip", "install"]
    # Qt downloads can stall on slower connections. Preserve an explicit user timeout.
    network = os.environ.copy()
    if uv:
        network.setdefault("UV_HTTP_TIMEOUT", "120")
    elif "PIP_DEFAULT_TIMEOUT" not in network:
        network.setdefault("PIP_TIMEOUT", "120")
    subprocess.run([*installer, "-r", requirements], check=True, env=network)

    if WINDOWS:
        launcher = scripts / "submint.cmd"
        body = '@echo off\r\n"%~dp0python.exe" -X utf8 "%~dp0..\\..\\app\\submint.py" %*\r\n'
    else:
        launcher = scripts / "submint"
        body = '#!/bin/sh\nbin=$(dirname "$0")\nexec "$bin/python" -X utf8 "$bin/../../app/submint.py" "$@"\n'
    launcher.write_bytes(body.encode("ascii"))
    if not WINDOWS:
        launcher.chmod(0o755)
    print(f"Installed: {launcher}")
    print("Activate .submint to run submint --help" + ("" if cli_only else " or submint gui"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli-only", action="store_true", help="Skip the Qt desktop interface")
    try:
        install(parser.parse_args().cli_only)
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from None
