#!/bin/sh
# Used by install.sh when no compatible Python is available.
set -eu
root=$(CDPATH= cd "$(dirname "$0")/.." && pwd)
dir="$root/.submint/bootstrap"
if command -v uv >/dev/null 2>&1; then
    uv=uv
else
    case "$(uname -s)-$(uname -m)" in
        Darwin-arm64)
            target=aarch64-apple-darwin
            sha=81b811b57e4624df7ed3aac148e0359100d9962f3d9dce00aec533dc2e086731 ;;
        Darwin-x86_64)
            target=x86_64-apple-darwin
            sha=20c47e4c1f630b8abaff8c291fa9b9aa300fef92c4fbff95adf198b55287cda7 ;;
        Linux-x86_64)
            target=x86_64-unknown-linux-gnu
            sha=c5221ff41b7892bfc223543883600125f6a47fe845093e0f5bdff4f359196d83 ;;
        *) echo "Unsupported platform. Install Python 3.10-3.12 manually." >&2; exit 1 ;;
    esac
    mkdir -p "$dir"
    archive="$dir/uv.tar.gz"
    curl -fL --proto '=https' "https://github.com/astral-sh/uv/releases/download/0.13.7/uv-$target.tar.gz" -o "$archive"
    if command -v sha256sum >/dev/null 2>&1; then
        actual=$(sha256sum < "$archive")
    else
        actual=$(shasum -a 256 < "$archive")
    fi
    [ "${actual%% *}" = "$sha" ] || { echo "uv SHA-256 mismatch." >&2; exit 1; }
    uv="$dir/uv"
    tar -xOzf "$archive" "uv-$target/uv" > "$uv"
    chmod 755 "$uv"
fi
export UV_PYTHON_INSTALL_DIR="$root/.submint/managed"
export UV_PYTHON_BIN_DIR="$dir"
exec "$uv" run --no-project --no-config --managed-python --python 3.11 python "$root/install.py" "$@"
