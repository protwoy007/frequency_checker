# Signal Radar
Live view of nearby Bluetooth, Wi-Fi and radio signals. By Khaled, 2026.

Still in progress. For radio signals, use an RTL-SDR USB dongle.

## Run
- Windows: `start_radar.bat`
- Linux: `sh start_radar.sh`
- Opens at http://127.0.0.1:8765
- Upgrading from an older copy: `pip install -U -r requirements.txt`

Needs Python 3.10+.

## Optional
- Radio: `pip install "pyrtlsdr[lib]" numpy` and install the dongle driver (Windows: WinUSB via Zadig).
- Wi-Fi vendor names: `python update_oui.py`

## Limits
- Distance is an estimate.
- Direction is a manual sweep, for Bluetooth and Wi-Fi only.
- Very wide radio ranges are covered over several sweeps.
- SoapySDR devices are detected but not scanned yet.

## License
MIT, (c) 2026 Khaled.
