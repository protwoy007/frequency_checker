#!/usr/bin/env sh
# Signal Radar launcher for Linux (Wi-Fi scan needs NetworkManager / nmcli)
cd "$(dirname "$0")" || exit 1
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/python -c "import bleak, aiohttp" 2>/dev/null || .venv/bin/python -m pip install -r requirements.txt || exit 1
exec .venv/bin/python ble_radar.py "$@"
