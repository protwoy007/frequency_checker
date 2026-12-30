"""
Signal Radar Pro - Passively listens for nearby Bluetooth Low Energy, Wi-Fi,
and wideband Radio Frequency (RF) spectrum signals, and identifies what device
or service each frequency can come from.

    pip install -r requirements.txt
    python ble_radar.py            # real BLE/Wi-Fi + auto-detect SDR (fallback: RF sim)

Optional real wideband radio hardware:
    pip install pyrtlsdr numpy     # enables RTL-SDR USB dongles (24-1766 MHz)

Scanning is passive listening: nothing here pairs with, transmits to, or writes
to any device. The optional "Read device info" button connects to ONE BLE device
you select and only reads exposed GATT characteristics.
"""
import argparse
import asyncio
import math
import random
import re
import struct
import subprocess
import sys
import time
import webbrowser
from collections import Counter, deque
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

import rf_db
from rf_scanner import RFScanner

HERE = Path(__file__).parent

# ---------------------------------------------------------------- BLE lookups
COMPANIES = {
    0x0002: "Intel", 0x0006: "Microsoft", 0x000A: "Qualcomm",
    0x000D: "Texas Instruments", 0x000F: "Broadcom", 0x0046: "MediaTek",
    0x004C: "Apple", 0x0059: "Nordic Semiconductor", 0x0065: "HP",
    0x0075: "Samsung", 0x0087: "Garmin", 0x009E: "Bose",
    0x00C4: "LG Electronics", 0x00E0: "Google", 0x0104: "Realtek",
    0x012D: "Sony", 0x0157: "Anhui Huami (Amazfit)", 0x0171: "Amazon",
    0x027D: "Huawei", 0x02E5: "Espressif (ESP32)", 0x038F: "Xiaomi",
    0x0499: "Ruuvi Innovations", 0x0590: "Purism", 0x0822: "Adafruit",
    0x0969: "Woan / SwitchBot", 0x0B0F: "OnePlus",
}

SERVICES = {
    0x1800: "Generic Access", 0x1801: "Generic Attribute", 0x180A: "Device Information",
    0x180D: "Heart Rate", 0x180F: "Battery", 0x1810: "Blood Pressure",
    0x1812: "Human Interface Device", 0x1814: "Running Speed", 0x1816: "Cycling Speed",
    0x181A: "Environmental Sensing", 0x181C: "User Data", 0x1826: "Fitness Machine",
    0xFD5A: "Samsung SmartTag", 0xFD6F: "Exposure Notification",
    0xFD82: "Sony Fast Pair", 0xFE2C: "Google Fast Pair",
    0xFE9F: "Google", 0xFEAA: "Eddystone Beacon", 0xFEED: "Tile Tracker",
    0xFEF3: "Google", 0xFFF0: "Vendor IoT Service",
}

CHARS = {
    0x2A00: "Device Name", 0x2A01: "Appearance", 0x2A19: "Battery Level",
    0x2A24: "Model Number", 0x2A25: "Serial Number", 0x2A26: "Firmware Revision",
    0x2A27: "Hardware Revision", 0x2A28: "Software Revision",
    0x2A29: "Manufacturer Name", 0x2A37: "Heart Rate Measurement", 0x2A50: "PnP ID",
}

APPLE_TYPES = {
    0x02: "iBeacon", 0x05: "AirDrop", 0x07: "AirPods / Proximity Pairing",
    0x09: "AirPlay Target", 0x0C: "Handoff", 0x0F: "Nearby Action",
    0x10: "Nearby Info (iPhone/iPad/Mac)", 0x12: "Find My Network / AirTag",
}

BASE_SUFFIX = "-0000-1000-8000-00805f9b34fb"


def short_uuid(u: str):
    u = u.lower()
    if u.endswith(BASE_SUFFIX) and u.startswith("0000"):
        return int(u[4:8], 16)
    return None


def uuid_name(u: str, table):
    s = short_uuid(u)
    return table.get(s, "") if s is not None else ""


def printable(b: bytes):
    try:
        t = b.decode("utf-8")
        return t if t and all(c.isprintable() for c in t) else ""
    except UnicodeDecodeError:
        return ""


# ---------------------------------------------------------------- BLE state
devices: dict[str, dict] = {}
adv_times: deque = deque()
state = {"mode": "scan", "error": None, "started": time.time(), "adv_total": 0}
rf_scanner = RFScanner(initial_mode="auto")


def record(addr, name, rssi, tx, mfr, sdata, uuids):
    now = time.time()
    d = devices.get(addr)
    if d is None:
        d = devices[addr] = {
            "address": addr, "name": None, "first": now, "count": 0,
            "hist": deque(maxlen=120), "last_hist": 0.0,
            "mfr": {}, "sdata": {}, "uuids": set(), "tx": None, "rssi": rssi,
        }
    d["last"] = now
    d["count"] += 1
    d["rssi"] = rssi
    if name:
        d["name"] = name
    if tx is not None:
        d["tx"] = tx
    for k, v in (mfr or {}).items():
        d["mfr"][k] = bytes(v)
    for k, v in (sdata or {}).items():
        d["sdata"][k] = bytes(v)
    d["uuids"].update(u.lower() for u in (uuids or []))
    if now - d["last_hist"] >= 1.0:
        d["hist"].append(rssi)
        d["last_hist"] = now
    adv_times.append(now)
    state["adv_total"] += 1


def parse_apple(data: bytes):
    if not data:
        return "", ""
    label = APPLE_TYPES.get(data[0], f"Apple message 0x{data[0]:02x}")
    extra = ""
    if data[0] == 0x02 and len(data) >= 23:
        u = data[2:18].hex()
        uuid = f"{u[:8]}-{u[8:12]}-{u[12:16]}-{u[16:20]}-{u[20:]}"
        major, minor = struct.unpack(">HH", data[18:22])
        power = struct.unpack("b", data[22:23])[0]
        extra = f"uuid {uuid}  major {major}  minor {minor}  calibrated power {power} dBm @1 m"
    return label, extra


def public(d, now):
    hist = list(d["hist"]) or [d["rssi"]]
    recent = hist[-5:]
    avg = sum(recent) / len(recent)
    ref = -59
    mfr_out, hint, extra = [], "", ""
    for cid, data in d["mfr"].items():
        item = {"id": f"0x{cid:04x}", "vendor": COMPANIES.get(cid, "Unknown company"),
                "hex": data.hex(), "note": ""}
        if cid == 0x004C:
            label, ex = parse_apple(data)
            item["note"] = label
            hint = hint or label
            if ex:
                extra = ex
                if data[0] == 0x02 and len(data) >= 23:
                    ref = struct.unpack("b", data[22:23])[0]
        elif cid == 0x0006:
            item["note"] = "Windows / Swift Pair"
            hint = hint or "Windows / Swift Pair"
        elif cid == 0x0075 and not hint:
            item["note"] = "Samsung device"
        mfr_out.append(item)
    services = [{"uuid": u, "name": uuid_name(u, SERVICES)} for u in sorted(d["uuids"])]
    if not hint:
        hint = next((s["name"] for s in services if s["name"]), "")
    vendor = next((m["vendor"] for m in mfr_out if m["vendor"] != "Unknown company"), "")
    if not vendor and mfr_out:
        vendor = mfr_out[0]["vendor"]
    dist = 10 ** ((ref - avg) / (10 * 2.5))
    return {
        "address": d["address"], "name": d["name"], "vendor": vendor, "type": hint,
        "rssi": d["rssi"], "avg": round(avg, 1), "tx": d["tx"],
        "freq_hint": "2.402–2.480 GHz (BLE)",
        "distance": round(dist, 1), "age": round(now - d["last"], 1),
        "seen_for": round(now - d["first"]), "count": d["count"],
        "hist": hist, "mfr": mfr_out, "extra": extra, "services": services,
        "sdata": [{"uuid": k, "name": uuid_name(k, SERVICES), "hex": v.hex()}
                  for k, v in d["sdata"].items()],
    }


# ---------------------------------------------------------------- BLE scanners
async def scan_loop():
    from bleak import BleakScanner

    def on_adv(device, adv):
        record(device.address, adv.local_name or device.name, adv.rssi,
               adv.tx_power, adv.manufacturer_data, adv.service_data, adv.service_uuids)

    while True:
        try:
            async with BleakScanner(on_adv):
                state["error"] = None
                while True:
                    await asyncio.sleep(1)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            state["error"] = f"{type(e).__name__}: {e}"
            await asyncio.sleep(3)


# ---------------------------------------------------------------- GATT (read-only)
gatt_lock = asyncio.Lock()


async def gatt_read(request):
    addr = request.match_info["addr"]
    out = {"address": addr, "services": []}
    if gatt_lock.locked():
        return web.json_response({**out, "error": "Another connection is in progress."})
    from bleak import BleakClient
    async with gatt_lock:
        try:
            async with BleakClient(addr, timeout=15) as client:
                for s in client.services:
                    svc = {"uuid": s.uuid, "name": uuid_name(s.uuid, SERVICES), "chars": []}
                    for ch in s.characteristics:
                        item = {"uuid": ch.uuid, "name": uuid_name(ch.uuid, CHARS), "props": list(ch.properties)}
                        if "read" in ch.properties:
                            try:
                                v = bytes(await asyncio.wait_for(client.read_gatt_char(ch), 5))
                                item["hex"] = v.hex()
                                if short_uuid(ch.uuid) == 0x2A19 and v:
                                    item["text"] = f"{v[0]} %"
                                else:
                                    item["text"] = printable(v)
                            except Exception as e:
                                item["error"] = str(e)[:80] or type(e).__name__
                        svc["chars"].append(item)
                    out["services"].append(svc)
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {e}" or "Could not connect"
    return web.json_response(out)


# ---------------------------------------------------------------- Wi-Fi
wifi = {"nets": {}, "error": None, "wanted": 0.0, "last_scan": 0.0}
OUI: dict[str, str] = {}
GEN = {"802.11be": "Wi-Fi 7", "802.11ax": "Wi-Fi 6", "802.11ac": "Wi-Fi 5",
       "802.11n": "Wi-Fi 4", "802.11g": "Wi-Fi 3", "802.11a": "Wi-Fi 2", "802.11b": "Wi-Fi 1"}


def load_oui():
    f = HERE / "oui.txt"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"([0-9A-F]{2})-([0-9A-F]{2})-([0-9A-F]{2})\s+\(hex\)\s+(.+)", line)
        if m:
            OUI["".join(m.group(1, 2, 3))] = m.group(4).strip()


def wifi_security_grade(auth: str) -> str:
    a = (auth or "").lower()
    if not a or "open" in a:
        return "risky"
    if "wep" in a:
        return "broken"
    if "wpa3" in a:
        return "strong"
    if "wpa2" in a:
        return "good"
    if "wpa" in a:
        return "weak"
    return "unknown"


def wifi_channel_freq_mhz(band: str, ch: int) -> float:
    if not ch:
        return 0.0
    if "2.4" in band or (not band.startswith(("5", "6")) and 1 <= ch <= 14):
        return 2407.0 + ch * 5.0 if ch < 14 else 2484.0
    if "6" in band:
        return 5950.0 + ch * 5.0
    return 5000.0 + ch * 5.0


def parse_netsh(text):
    out, ssid, auth, enc, cur = [], "", "", "", None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"SSID\s+\d+\s*:\s*(.*)$", line)
        if m:
            ssid, auth, enc, cur = m.group(1).strip(), "", "", None
            continue
        m = re.match(r"BSSID\s+\d+\s*:\s*(\S+)", line)
        if m:
            cur = {"ssid": ssid, "bssid": m.group(1).lower(), "auth": auth, "enc": enc,
                   "signal": 0, "band": "", "channel": 0, "radio": ""}
            out.append(cur)
            continue
        k, _, v = line.partition(":")
        k, v = k.strip().lower(), v.strip()
        if cur is None:
            if k == "authentication":
                auth = v
            elif k == "encryption":
                enc = v
        elif k == "signal":
            cur["signal"] = int(re.sub(r"\D", "", v) or 0)
        elif k == "radio type":
            cur["radio"] = v
        elif k == "band":
            cur["band"] = v
        elif k == "channel":
            cur["channel"] = int(v) if v.isdigit() else 0
    return out


def parse_nmcli(text):
    out = []
    for line in text.splitlines():
        f = [x.replace("\\:", ":") for x in re.split(r"(?<!\\):", line)]
        if len(f) < 6:
            continue
        ssid, bssid, chan, freq, sig, sec = f[:6]
        mhz = int(freq.split()[0]) if freq.strip() else 0
        out.append({"ssid": ssid, "bssid": bssid.lower(), "auth": sec or "Open", "enc": "",
                    "signal": int(sig or 0), "channel": int(chan or 0), "radio": "",
                    "band": "2.4 GHz" if mhz < 3000 else "5 GHz" if mhz < 5925 else "6 GHz"})
    return out


def scan_wifi_blocking():
    if sys.platform == "win32":
        r = subprocess.run(["netsh", "wlan", "show", "networks", "mode=bssid"], capture_output=True,
                           text=True, errors="replace", timeout=20, creationflags=0x08000000)
        nets = parse_netsh(r.stdout)
        if not nets:
            raise RuntimeError(((r.stdout + r.stderr).strip() or "No networks found. Is Wi-Fi turned on?")[:240])
        return nets
    if sys.platform.startswith("linux"):
        r = subprocess.run(["nmcli", "-t", "-f", "SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY", "dev", "wifi",
                            "list", "--rescan", "yes"], capture_output=True, text=True, errors="replace", timeout=30)
        nets = parse_nmcli(r.stdout)
        if not nets:
            raise RuntimeError((r.stderr.strip() or "No networks found.")[:240])
        return nets
    raise RuntimeError("Wi-Fi scanning is supported on Windows and Linux only.")


def record_wifi(nets):
    now = time.time()
    for n in nets:
        d = wifi["nets"].get(n["bssid"])
        if d is None:
            d = wifi["nets"][n["bssid"]] = {"first": now, "scans": 0, "hist": deque(maxlen=60)}
        d.update(n)
        d["last"] = now
        d["scans"] += 1
        d["hist"].append(n["signal"] / 2 - 100)


def public_wifi(d, now, same):
    h = list(d["hist"])
    avg = sum(h[-3:]) / len(h[-3:])
    ch = d["channel"]
    b = d["band"]
    band = "2.4 GHz" if "2.4" in b else "6 GHz" if b.startswith("6") else "5 GHz" if b else ("2.4 GHz" if 0 < ch <= 14 else "5 GHz")
    ref = -40 if band == "2.4 GHz" else -47
    dist = 10 ** ((ref - avg) / 30)
    mac = d["bssid"].replace(":", "").replace("-", "").upper()
    return {
        "ssid": d["ssid"], "bssid": d["bssid"], "vendor": OUI.get(mac[:6], ""),
        "local": bool(int(mac[:2], 16) & 2), "band": band, "channel": ch,
        "freq_mhz": wifi_channel_freq_mhz(band, ch),
        "radio": d["radio"], "gen": GEN.get(d["radio"], ""), "auth": d["auth"], "enc": d["enc"],
        "sec_grade": wifi_security_grade(d["auth"]),
        "signal": d["signal"], "rssi": round(h[-1], 1), "avg": round(avg, 1), "distance": round(dist, 1),
        "age": round(now - d["last"], 1), "seen_for": round(now - d["first"]), "scans": d["scans"],
        "same_ssid": same, "hist": h,
    }


def prune(max_age=600):
    """Forget devices not seen for a while, so memory does not grow forever."""
    cutoff = time.time() - max_age
    for store in (devices, wifi["nets"]):
        for k in [k for k, v in store.items() if v.get("last", 0) < cutoff]:
            del store[k]


async def wifi_loop():
    while True:
        prune()
        if time.time() < wifi["wanted"]:
            try:
                nets = await asyncio.to_thread(scan_wifi_blocking)
                record_wifi(nets)
                wifi["error"] = None
                wifi["last_scan"] = time.time()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                wifi["error"] = str(e) or type(e).__name__
        await asyncio.sleep(3)


# ---------------------------------------------------------------- Web API
async def api_requirements(request):
    def check_import(mod):
        try:
            __import__(mod)
            return True
        except Exception:
            return False

    caps = rf_scanner.capabilities()
    bt_ok = state["error"] is None
    wifi_ok = wifi["error"] is None
    sdr_hw = caps["active_mode"] == "rtlsdr"
    has_bleak = check_import("bleak")
    has_aiohttp = check_import("aiohttp")
    py_ok = sys.version_info >= (3, 10)
    ble_ready = has_bleak and bt_ok
    wifi_ready = wifi_ok
    rf_ready = sdr_hw and caps["has_numpy"]

    items = [
        {"name": "Python 3.10+", "ok": py_ok, "detail": f"v{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", "kind": "core"},
        {"name": "bleak (Bluetooth LE)", "ok": has_bleak, "detail": "Installed" if has_bleak else "pip install bleak", "kind": "ble"},
        {"name": "aiohttp (Server)", "ok": has_aiohttp, "detail": "Installed" if has_aiohttp else "pip install aiohttp", "kind": "core"},
        {"name": "Bluetooth Adapter", "ok": bt_ok, "detail": state["error"] or "Ready", "kind": "ble"},
        {"name": "Wi-Fi Scanner", "ok": wifi_ok, "detail": wifi["error"] or "Ready", "kind": "wifi"},
        {"name": "numpy (Fast FFT)", "ok": caps["has_numpy"], "detail": "Installed" if caps["has_numpy"] else "pip install numpy", "kind": "rf"},
        {"name": "pyrtlsdr (RTL-SDR Driver)", "ok": caps["has_rtlsdr"], "detail": "Installed" if caps["has_rtlsdr"] else "pip install pyrtlsdr", "kind": "rf"},
        {"name": "SoapySDR (HackRF / Airspy)", "ok": caps["has_soapysdr"], "detail": "Optional", "kind": "rf"},
        {"name": "USB SDR Receiver", "ok": sdr_hw, "detail": caps["hardware_info"], "kind": "rf"},
    ]

    # Visual "What can MY device do?" task check
    tasks = [
        {"id": "bt_scan", "icon": "bt", "title": "Bluetooth Devices", "range": "1–30 m",
         "status": "ready" if ble_ready else "blocked", "badge": "CAN DO" if ble_ready else "FIX BT",
         "need": "Ready" if ble_ready else "Turn on Bluetooth / install bleak"},
        {"id": "wifi_scan", "icon": "wifi", "title": "Wi-Fi Networks", "range": "15–100 m",
         "status": "ready" if wifi_ready else "blocked", "badge": "CAN DO" if wifi_ready else "FIX WI-FI",
         "need": "Ready" if wifi_ready else "Turn on Wi-Fi & Location"},
        {"id": "dir_sweep", "icon": "compass", "title": "Direction Sweep", "range": "BLE / Wi-Fi",
         "status": "ready" if (ble_ready or wifi_ready) else "blocked", "badge": "CAN DO" if (ble_ready or wifi_ready) else "OFFLINE",
         "need": "Turn laptop N/E/S/W" if (ble_ready or wifi_ready) else "Needs BT or Wi-Fi"},
        {"id": "rf_fm", "icon": "radio", "title": "FM Radio", "range": "87–108 MHz",
         "status": "ready" if rf_ready else "needs_hw", "badge": "CAN DO" if rf_ready else "NEEDS USB",
         "need": "Ready" if rf_ready else "Plug in RTL-SDR USB"},
        {"id": "rf_walkie", "icon": "walkie", "title": "Walkie / Key Fobs", "range": "137–470 MHz",
         "status": "ready" if rf_ready else "needs_hw", "badge": "CAN DO" if rf_ready else "NEEDS USB",
         "need": "Ready" if rf_ready else "Plug in RTL-SDR USB"},
        {"id": "rf_air", "icon": "plane", "title": "Aircraft / Airband", "range": "108–1090 MHz",
         "status": "ready" if rf_ready else "needs_hw", "badge": "CAN DO" if rf_ready else "NEEDS USB",
         "need": "Ready" if rf_ready else "Plug in RTL-SDR USB"},
        {"id": "rf_cell", "icon": "tower", "title": "Mobile Towers", "range": "700 / 900 MHz",
         "status": "ready" if rf_ready else "needs_hw", "badge": "CAN DO" if rf_ready else "NEEDS USB",
         "need": "Ready" if rf_ready else "Plug in RTL-SDR USB"},
        {"id": "rf_lookup", "icon": "search", "title": "Frequency Lookup", "range": "3 kHz–60 GHz",
         "status": "ready", "badge": "CAN DO",
         "need": "Always available"},
    ]
    ready_count = sum(1 for t in tasks if t["status"] == "ready")

    return web.json_response({
        "mode": state["mode"],
        "platform": sys.platform,
        "checked_at": time.strftime("%H:%M:%S"),
        "score": {"ready": ready_count, "total": len(tasks)},
        "tasks": tasks,
        "items": items,
        "sdr_ready": sdr_hw,
        "install_core": "pip install -r requirements.txt",
        "install_rf": "pip install pyrtlsdr numpy",
    })


async def api_devices(request):
    now = time.time()
    while adv_times and now - adv_times[0] > 10:
        adv_times.popleft()
    return web.json_response({
        "mode": state["mode"], "error": state["error"],
        "uptime": round(now - state["started"]),
        "adv_per_sec": round(len(adv_times) / 10, 1),
        "adv_total": state["adv_total"],
        "devices": [public(d, now) for d in devices.values()],
    })


async def api_wifi(request):
    wifi["wanted"] = time.time() + 20
    now = time.time()
    nets = list(wifi["nets"].values())
    count = Counter(n["ssid"] for n in nets if n["ssid"])
    return web.json_response({
        "mode": state["mode"], "error": wifi["error"], "last_scan": wifi["last_scan"], "oui": bool(OUI),
        "networks": [public_wifi(n, now, count.get(n["ssid"], 0)) for n in nets],
    })


async def api_rf(request):
    return web.json_response(rf_scanner.snapshot())


async def api_rf_config(request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        return web.json_response({"error": "Body must be a JSON object"}, status=400)
    try:
        for key in ("start_mhz", "end_mhz", "gain_db", "threshold_db"):
            if payload.get(key) is not None and not math.isfinite(float(payload[key])):
                raise ValueError(key)
    except (TypeError, ValueError):
        return web.json_response({"error": "Invalid number"}, status=400)
    return web.json_response(rf_scanner.configure(payload))


async def api_rf_lookup(request):
    raw = request.query.get("freq", "").strip()
    unit = request.query.get("unit", "mhz").strip().lower()
    if not raw:
        return web.json_response({"error": "Missing 'freq' query parameter"}, status=400)
    try:
        val = float(raw)
    except ValueError:
        return web.json_response({"error": "Frequency must be a number"}, status=400)
    if not math.isfinite(val) or val <= 0:
        return web.json_response({"error": "Frequency must be positive"}, status=400)

    mult = {"hz": 1e-6, "khz": 1e-3, "mhz": 1.0, "ghz": 1e3}.get(unit, 1.0)
    freq_mhz = val * mult
    return web.json_response(rf_db.identify_frequency(freq_mhz))


async def api_rf_bands(request):
    bands = [
        {"low": lo, "high": hi, "name": name, "category": cat,
         "sources": srcs, "modulation": mod, "license": lic, "color": col}
        for lo, hi, name, cat, srcs, mod, lic, col in rf_db.BAND_ALLOCATIONS
    ]
    return web.json_response({"bands": bands, "presets": rf_db.PRESETS})


async def api_overview(request):
    now = time.time()
    wifi["wanted"] = now + 20
    rf_snap = rf_scanner.snapshot()
    ble_devs = [public(d, now) for d in devices.values()]
    ble_active = [d for d in ble_devs if d["age"] <= 10]
    nets = list(wifi["nets"].values())
    w_count = Counter(n["ssid"] for n in nets if n["ssid"])
    wifi_out = [public_wifi(n, now, w_count.get(n["ssid"], 0)) for n in nets]
    rf_dets = rf_snap["detections"]
    rf_active = [d for d in rf_dets if d["age"] <= 15]

    cat_counts = Counter(d["category"] for d in rf_dets)
    if ble_devs:
        cat_counts["Bluetooth LE"] += len(ble_devs)
    if wifi_out:
        cat_counts["Wi-Fi APs"] += len(wifi_out)

    # Bands actively detected near user
    bands_near = []
    if ble_active:
        best_ble = max(ble_active, key=lambda d: d["avg"])
        bands_near.append({"band": "2.4 GHz BLE", "count": len(ble_active), "peak": round(best_ble["avg"], 1), "range": "Short (1–30 m)", "color": "#00e5ff"})
    for wb_name, rng, col in (("2.4 GHz", "Medium (30–100 m)", "#10f5a0"), ("5 GHz", "Short-Med (15–50 m)", "#8b5cf6"), ("6 GHz", "Short (10–30 m)", "#f59e0b")):
        grp = [n for n in wifi_out if n["band"] == wb_name]
        if grp:
            bands_near.append({"band": f"{wb_name} Wi-Fi", "count": len(grp), "peak": round(max(n["avg"] for n in grp), 1), "range": rng, "color": col})
    rf_band_map: dict[str, list] = {}
    for d in rf_active:
        rf_band_map.setdefault(d["category"], []).append(d)
    for cat, grp in list(rf_band_map.items())[:5]:
        long_range = cat in ("Broadcast", "Aviation", "Cellular", "Maritime", "Satellite", "Satellite / Nav", "Weather")
        bands_near.append({"band": cat, "count": len(grp), "peak": round(max(x["peak_dbm"] for x in grp), 1),
                           "range": "High / Long Range" if long_range else "Local / Medium", "color": grp[0]["color"]})

    # High-range / strong proximity alerts
    alerts = []
    for d in sorted(ble_active, key=lambda x: x["avg"], reverse=True)[:3]:
        if d["avg"] >= -58:
            alerts.append({"level": "high", "kind": "BLE", "title": d["name"] or d["address"], "detail": f"{round(d['avg'])} dBm · ≈{d['distance']} m"})
    for n in sorted(wifi_out, key=lambda x: x["avg"], reverse=True):
        if n["sec_grade"] == "risky":
            alerts.append({"level": "warn", "kind": "OPEN WI-FI", "title": n["ssid"] or n["bssid"], "detail": f"{n['band']} Ch {n['channel']} · No password"})
        elif n["avg"] >= -52:
            alerts.append({"level": "high", "kind": "WI-FI", "title": n["ssid"] or n["bssid"], "detail": f"{round(n['avg'])} dBm · {n['band']}"})
    for r in sorted(rf_active, key=lambda x: x["snr"], reverse=True)[:3]:
        if r["snr"] >= 18:
            alerts.append({"level": "high", "kind": "RF", "title": f"{r['formatted']} ({r['category']})", "detail": f"SNR +{r['snr']} dB · {r['peak_dbm']} dBm"})

    # Mini radar map unified items (nearest BLE + Wi-Fi)
    mini_map = []
    for d in sorted(ble_devs, key=lambda x: x["avg"], reverse=True)[:10]:
        mini_map.append({"key": "bt:" + d["address"], "kind": "bt", "label": d["name"] or d["address"],
                         "distance": d["distance"], "rssi": d["avg"], "stale": d["age"] > 10})
    for n in sorted(wifi_out, key=lambda x: x["avg"], reverse=True)[:10]:
        mini_map.append({"key": "wf:" + n["bssid"], "kind": "wf", "label": n["ssid"] or n["bssid"],
                         "distance": n["distance"], "rssi": n["avg"], "stale": n["age"] > 20})

    return web.json_response({
        "mode": state["mode"],
        "uptime": round(now - state["started"]),
        "counts": {
            "ble_total": len(ble_devs),
            "ble_active": len(ble_active),
            "wifi_aps": len(wifi_out),
            "wifi_open": sum(1 for n in wifi_out if n["sec_grade"] == "risky"),
            "rf_total": len(rf_dets),
            "rf_active": len(rf_active),
        },
        "rf_capabilities": rf_snap["capabilities"],
        "strongest": {
            "ble": max(ble_devs, key=lambda d: d["avg"], default=None),
            "wifi": max(wifi_out, key=lambda n: n["avg"], default=None),
            "rf": max(rf_dets, key=lambda r: r["peak_dbm"], default=None),
        },
        "bands_near": bands_near,
        "high_range_alerts": alerts[:8],
        "mini_map": mini_map,
        "categories": dict(cat_counts.most_common(12)),
        "recent_rf": rf_snap["recent_events"][:8],
    })


async def index(request):
    return web.FileResponse(HERE / "all.html")


async def advanced(request):
    return web.FileResponse(HERE / "index.html")


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


@web.middleware
async def guard(request, handler):
    # Stops other websites from reading or controlling the local scanner
    if request.app["local_only"] and request.url.host not in LOCAL_HOSTS:
        raise web.HTTPForbidden(text="Bad host")
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
        raise web.HTTPForbidden(text="Cross-site request blocked")
    resp = await handler(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


async def on_start(app):
    app["task"] = asyncio.create_task(scan_loop())
    app["wtask"] = asyncio.create_task(wifi_loop())
    app["rftask"] = asyncio.create_task(rf_scanner.loop())


async def on_stop(app):
    for k in ("task", "wtask", "rftask"):
        if k in app:
            app[k].cancel()


def main():
    global rf_scanner
    ap = argparse.ArgumentParser(description="Signal Radar Pro - BLE, Wi-Fi & Wideband RF dashboard")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="keep 127.0.0.1 so only this PC can open it")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    state["mode"] = "scan"
    load_oui()

    app = web.Application(middlewares=[guard])
    app["local_only"] = args.host in LOCAL_HOSTS
    app.add_routes([
        web.get("/", index),
        web.get("/advanced", advanced),
        web.get("/api/requirements", api_requirements),
        web.get("/api/devices", api_devices),
        web.get("/api/wifi", api_wifi),
        web.get("/api/rf", api_rf),
        web.post("/api/rf/config", api_rf_config),
        web.get("/api/rf/lookup", api_rf_lookup),
        web.get("/api/rf/bands", api_rf_bands),
        web.get("/api/overview", api_overview),
        web.post("/api/gatt/{addr}", gatt_read),
    ])
    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    url = f"http://{args.host}:{args.port}"
    print(f"Signal Radar Pro ({state['mode']}) | RF: {rf_scanner.hardware_info} -> {url}   Ctrl+C to stop")
    if not args.no_browser:
        webbrowser.open(url)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
