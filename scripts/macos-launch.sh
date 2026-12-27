#!/bin/bash
# Finder starts the app with a minimal PATH and a read-only bundle.
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
base="$HOME/Library/Application Support/SubMintAI/0.1.0"
resources="$(cd "$(dirname "$0")/../Resources" && pwd)"
mkdir -p "$base"
cd "$base"
if [[ ! -f .desktop-ready ]]; then
    if [[ ${1:-} != --install-only ]]; then
        osascript -e 'display dialog "SubMintAI will download Python dependencies and open when setup finishes. This may take several minutes." buttons {"Cancel", "Install"} default button "Install" cancel button "Cancel"'
    fi
    if ! (ditto "$resources/setup" "$base" && bash install.sh) >install.log 2>&1; then
        if [[ ${1:-} == --install-only ]]; then
            cat install.log >&2
        else
            open -a TextEdit "$base/install.log"
        fi
        exit 1
    fi
    touch .desktop-ready
fi
if [[ ${1:-} != --install-only ]]; then
    exec .submint/bin/submint gui
fi
