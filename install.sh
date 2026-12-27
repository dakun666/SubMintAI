#!/bin/sh
set -eu
root=$(CDPATH= cd "$(dirname "$0")" && pwd)
machine=$(uname -m)
if [ -f "$root/PLATFORM.txt" ]; then
    case "$(cat "$root/PLATFORM.txt")-$(uname -s)-$machine" in
        macos-arm64-Darwin-arm64|macos-x64-Darwin-x86_64|linux-x86_64-Linux-x86_64) ;;
        *) echo "Use the SubMintAI package for your native platform and architecture." >&2; exit 1 ;;
    esac
fi
if [ -d "$root/.submint/Scripts" ]; then
    echo "Incompatible .submint environment. Use a separate checkout for each platform." >&2
    exit 1
fi
if [ -f "$root/.submint/pyvenv.cfg" ]; then
    exec "$root/.submint/bin/python" "$root/install.py" "$@"
fi
for python in python3.11 python3.12 python3.10 python3 python; do
    if "$python" -c 'import ensurepip, platform, sys, venv
sys.exit(platform.machine() != sys.argv[1] or sys.version_info[:2] not in ((3,10),(3,11),(3,12)))' "$machine" 2>/dev/null; then
        exec "$python" "$root/install.py" "$@"
    fi
done
exec sh "$root/scripts/bootstrap.sh" "$@"
