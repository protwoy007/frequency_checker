"""Download the IEEE vendor list (oui.txt) so Wi-Fi networks show a maker name."""
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://standards-oui.ieee.org/oui/oui.txt"

data = urlopen(Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
if b"(hex)" not in data:
    raise SystemExit("Download failed: unexpected file content")
Path(__file__).with_name("oui.txt").write_bytes(data)
print(f"Saved oui.txt ({len(data) // 1024} KB). Restart Signal Radar.")
