#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
rm -rf build/icon
mkdir -p build/icon
python .github/packaging/macos/build-icon.py \
    share/icons/com.rtosta.zapzap.svg build/icon/ZapZap.iconset
iconutil -c icns build/icon/ZapZap.iconset -o build/icon/ZapZap.icns
