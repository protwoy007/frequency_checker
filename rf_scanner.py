"""
Wideband RF Spectrum & SDR Scanner Engine.

Supports:
- Real SDR hardware via pyrtlsdr (RTL-SDR USB dongles, ~24-1766 MHz)
- Optional SoapySDR hardware (HackRF, Airspy, SDRplay, LimeSDR, PlutoSDR)

Also performs automatic signal spike detection, bandwidth estimation,
modulation hinting, peak-hold tracking, noise floor calculation, and
source identification via rf_db.identify_frequency().
"""
from __future__ import annotations

import asyncio
import math
import random
import time
from collections import deque

import rf_db

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None
    HAS_NUMPY = False

try:
    from rtlsdr import RtlSdr
    HAS_RTLSDR = True
except Exception:
    RtlSdr = None
    HAS_RTLSDR = False

try:
    import SoapySDR  # type: ignore
    HAS_SOAPYSDR = True
except Exception:
    SoapySDR = None
    HAS_SOAPYSDR = False


SURVEY = [(87.5, 108), (108, 137), (137, 169), (169, 174), (400, 432), (432, 470),
          (758, 790), (925, 957), (1089, 1091)]


class RFScanner:
    def __init__(self, initial_mode: str = "auto"):
        self.requested_mode = initial_mode  # "auto" | "rtlsdr" | "soapysdr"
        self.active_mode = "idle"
        self.hardware_info = "No SDR dongle detected"
        self.error: str | None = None

        self.start_mhz = 87.5
        self.end_mhz = 108.0
        self.bins = 256
        self.gain_db: float = 30.0
        self.threshold_db: float = 10.0
        self.paused = False
        self.survey = True
        self.wanted_until = 0.0
        self.last_update = 0.0
        self.sweep_count = 0

        self.spectrum: list[float] = []
        self.peak_hold: list[float] = []
        self.noise_floor: float = -95.0
        self.detections: dict[str, dict] = {}
        self.recent_events: deque = deque(maxlen=40)

        self._detect_hardware()

    def _detect_hardware(self):
        if self.requested_mode in ("auto", "rtlsdr") and HAS_RTLSDR:
            try:
                sdr = RtlSdr()
                try:
                    name = getattr(sdr, "device_name", None) or "RTL-SDR USB Receiver"
                    self.hardware_info = f"{name} (24–1766 MHz)"
                    self.active_mode = "rtlsdr"
                    self.error = None
                    return
                finally:
                    sdr.close()
            except Exception as e:
                if self.requested_mode == "rtlsdr":
                    self.error = f"RTL-SDR error: {e}"
                self.hardware_info = "No RTL-SDR USB dongle detected"

        if self.requested_mode in ("auto", "soapysdr") and HAS_SOAPYSDR:
            try:
                results = SoapySDR.Device.enumerate()
                if results:
                    label = results[0].get("label", "SoapySDR Device")
                    self.hardware_info = f"{label} (detected, scanning not supported yet)"
                    self.active_mode = "soapysdr"
                    self.error = None
                    return
            except Exception as e:
                if self.requested_mode == "soapysdr":
                    self.error = f"SoapySDR error: {e}"

        # Real-data-only default: NEVER inject fake RF data
        self.active_mode = "idle"
        if not HAS_RTLSDR and not HAS_SOAPYSDR:
            self.hardware_info = "No SDR driver installed"
        else:
            self.hardware_info = "No SDR dongle connected"

    def set_mode(self, mode: str):
        if mode not in ("auto", "real", "rtlsdr", "soapysdr"):
            return
        self.requested_mode = "auto" if mode == "real" else mode
        self.spectrum = []
        self.peak_hold = []
        self.detections.clear()
        self.recent_events.clear()
        self._detect_hardware()

    def capabilities(self) -> dict:
        return {
            "has_numpy": HAS_NUMPY,
            "has_rtlsdr": HAS_RTLSDR,
            "has_soapysdr": HAS_SOAPYSDR,
            "requested_mode": self.requested_mode,
            "active_mode": self.active_mode,
            "hardware_info": self.hardware_info,
        }

    def configure(self, payload: dict) -> dict:
        changed_range = False
        if "preset" in payload and payload["preset"]:
            preset = next((p for p in rf_db.PRESETS if p["id"] == payload["preset"]), None)
            if preset:
                self.start_mhz = float(preset["start_mhz"])
                self.end_mhz = float(preset["end_mhz"])
                changed_range = True

        if "start_mhz" in payload and payload["start_mhz"] is not None:
            self.start_mhz = max(0.01, min(60000.0, float(payload["start_mhz"])))
            changed_range = True
        if "end_mhz" in payload and payload["end_mhz"] is not None:
            self.end_mhz = max(self.start_mhz + 0.1, min(60000.0, float(payload["end_mhz"])))
            changed_range = True
        if self.end_mhz <= self.start_mhz:
            self.end_mhz = self.start_mhz + 1.0

        if "gain_db" in payload and payload["gain_db"] is not None:
            self.gain_db = max(0.0, min(50.0, float(payload["gain_db"])))
        if "threshold_db" in payload and payload["threshold_db"] is not None:
            self.threshold_db = max(3.0, min(40.0, float(payload["threshold_db"])))
        if "paused" in payload:
            self.paused = bool(payload["paused"])
        if "mode" in payload and payload["mode"] in ("auto", "rtlsdr", "soapysdr"):
            self.requested_mode = payload["mode"]
            self._detect_hardware()
        if changed_range:
            self.survey = False
        if payload.get("survey"):
            self.survey = True
        if payload.get("reset_peaks") or changed_range:
            self.peak_hold = []
        if payload.get("clear_detections"):
            self.detections.clear()
            self.recent_events.clear()
        return self.snapshot()

    # ------------------------------------------------------------ spectrum capture
    def _scan_rtlsdr_blocking(self) -> list[float]:
        if not HAS_RTLSDR or not HAS_NUMPY:
            raise RuntimeError("RTL-SDR scanning requires pyrtlsdr and numpy.")

        start = max(24.0, self.start_mhz)
        end = min(1766.0, self.end_mhz)
        if end <= start:
            end = start + 2.0
        span = end - start
        sample_rate = 2.4e6

        sdr = RtlSdr()
        try:
            sdr.sample_rate = sample_rate
            sdr.gain = self.gain_db

            if span <= 2.2:
                # Single FFT capture for fast real-time narrowband view
                sdr.center_freq = ((start + end) / 2.0) * 1e6
                samples = sdr.read_samples(16384)
                window = np.hanning(len(samples))
                spec = np.fft.fftshift(np.fft.fft(samples * window))
                pwr = 20.0 * np.log10(np.maximum(np.abs(spec) / len(samples), 1e-12))
                m = len(pwr) // 2
                pwr[m - 6:m + 7] = np.median(pwr)
                # Downsample to self.bins
                chunks = np.array_split(pwr, self.bins)
                return [round(float(np.max(c)), 1) for c in chunks]

            # Wideband stepped sweep (capped at 16 steps per cycle for responsiveness)
            max_steps = 16
            step_mhz = max(2.0, span / max_steps)
            # wide spans leave gaps, so shift the start each sweep to cover them over time
            offset = 2.0 * (self.sweep_count % math.ceil(step_mhz / 2.0))
            centers = np.arange(start + 1.0 + offset, end, step_mhz)
            out_freqs, out_pwr = [], []
            for c_mhz in centers:
                sdr.center_freq = float(c_mhz) * 1e6
                samples = sdr.read_samples(4096)
                window = np.hanning(len(samples))
                spec = np.fft.fftshift(np.fft.fft(samples * window))
                pwr = 20.0 * np.log10(np.maximum(np.abs(spec) / len(samples), 1e-12))
                m = len(pwr) // 2
                pwr[m - 6:m + 7] = np.median(pwr)
                freqs = np.linspace(c_mhz - 1.2, c_mhz + 1.2, len(pwr))
                out_freqs.append(freqs)
                out_pwr.append(pwr)
            all_f = np.concatenate(out_freqs)
            all_p = np.concatenate(out_pwr)
            edges = np.linspace(start, end, self.bins + 1)
            result = []
            fill = float(np.median(all_p))  # unmeasured bins must not skew the noise floor
            for i in range(self.bins):
                mask = (all_f >= edges[i]) & (all_f < edges[i + 1])
                result.append(round(float(np.max(all_p[mask])) if np.any(mask) else fill, 1))
            return result
        finally:
            sdr.close()

    # ------------------------------------------------------------ analysis
    def _analyze_and_record(self, vals: list[float]):
        if not vals:
            return
        now = time.time()
        sorted_vals = sorted(vals)
        # 30th percentile is a robust noise floor estimate even with lots of strong signals
        nf_idx = int(len(sorted_vals) * 0.30)
        self.noise_floor = round(sorted_vals[nf_idx], 1)

        if len(self.peak_hold) != len(vals):
            self.peak_hold = list(vals)
        else:
            self.peak_hold = [round(max(p - 0.15, v), 1) for p, v in zip(self.peak_hold, vals)]

        span = self.end_mhz - self.start_mhz
        step = span / max(len(vals) - 1, 1)
        trigger = self.noise_floor + self.threshold_db

        # Find contiguous spectral peaks above trigger
        i = 0
        while i < len(vals):
            if vals[i] >= trigger:
                j = i
                peak_i = i
                while j < len(vals) and vals[j] >= trigger:
                    if vals[j] > vals[peak_i]:
                        peak_i = j
                    j += 1
                center_mhz = self.start_mhz + peak_i * step
                bw_khz = max(step * (j - i) * 1000.0, step * 1000.0)
                peak_dbm = vals[peak_i]
                snr = round(peak_dbm - self.noise_floor, 1)
                self._record_detection(center_mhz, bw_khz, peak_dbm, snr, now)
                i = j + 1
            else:
                i += 1

    def _modulation_guess(self, freq_mhz: float, bw_khz: float) -> str:
        if 87.5 <= freq_mhz <= 108.0 and bw_khz >= 100:
            return "WFM Broadcast"
        if 118.0 <= freq_mhz <= 137.0:
            return "AM Voice / ACARS"
        if 1085.0 <= freq_mhz <= 1095.0:
            return "PPM (ADS-B)"
        if bw_khz >= 3000:
            return "Wideband OFDM / Data"
        if bw_khz >= 180 and (430 <= freq_mhz <= 438 or 863 <= freq_mhz <= 928):
            return "LoRa / FSK / Burst"
        if bw_khz <= 35:
            return "NFM / Narrowband CW"
        return "Digital / FSK / ASK"

    def _record_detection(self, freq_mhz: float, bw_khz: float, peak_dbm: float, snr: float, now: float):
        # Bucket key depends on band so nearby jitter merges into one signal row
        bucket_res = 0.05 if freq_mhz < 500 else (0.1 if freq_mhz < 1500 else 1.0)
        b_freq = round(round(freq_mhz / bucket_res) * bucket_res, 3)
        key = f"{b_freq:.3f}"
        d = self.detections.get(key)
        info = rf_db.identify_frequency(freq_mhz)
        mod_guess = self._modulation_guess(freq_mhz, bw_khz)
        is_new = d is None
        if d is None:
            d = self.detections[key] = {
                "key": key,
                "freq_mhz": round(freq_mhz, 3),
                "formatted": info["formatted"],
                "first": now,
                "last": now,
                "hits": 0,
                "peak_dbm": peak_dbm,
                "rssi": peak_dbm,
                "avg_dbm": peak_dbm,
                "snr": snr,
                "bw_khz": round(bw_khz, 1),
                "hist": deque(maxlen=60),
                "mod_guess": mod_guess,
                "info": info,
            }
            self.recent_events.appendleft({
                "time": now,
                "freq_mhz": round(freq_mhz, 3),
                "formatted": info["formatted"],
                "source": info["spot"]["title"] if info["spot"] else info["primary"]["name"],
                "snr": snr,
                "peak_dbm": peak_dbm,
            })

        d["last"] = now
        d["hits"] += 1
        d["rssi"] = peak_dbm
        d["peak_dbm"] = max(d["peak_dbm"], peak_dbm)
        d["avg_dbm"] = round(d["avg_dbm"] * 0.75 + peak_dbm * 0.25, 1)
        d["snr"] = max(d["snr"], snr) if is_new else round(d["snr"] * 0.7 + snr * 0.3, 1)
        d["bw_khz"] = round(max(d["bw_khz"] * 0.7 + bw_khz * 0.3, bw_khz), 1)
        d["mod_guess"] = mod_guess
        d["hist"].append(peak_dbm)

        # Keep registry bounded
        if len(self.detections) > 150:
            oldest_key = min(self.detections.keys(), key=lambda k: self.detections[k]["last"])
            self.detections.pop(oldest_key, None)

    async def loop(self):
        while True:
            if not self.paused and time.time() < self.wanted_until:
                try:
                    if self.active_mode == "rtlsdr":
                        if self.survey:
                            self.start_mhz, self.end_mhz = SURVEY[self.sweep_count % len(SURVEY)]
                            self.peak_hold = []
                        vals = await asyncio.to_thread(self._scan_rtlsdr_blocking)
                        self.error = None
                        self.spectrum = vals
                        self._analyze_and_record(vals)
                        self.last_update = time.time()
                        self.sweep_count += 1
                    else:
                        # Real mode with no SDR hardware connected: stay idle, zero fake data
                        self.error = None
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.error = str(e) or type(e).__name__
            await asyncio.sleep(0.3)

    def snapshot(self) -> dict:
        now = time.time()
        self.wanted_until = now + 20.0
        dets = []
        for d in sorted(self.detections.values(), key=lambda x: x["last"], reverse=True):
            info = d["info"]
            dets.append({
                "key": d["key"],
                "freq_mhz": d["freq_mhz"],
                "formatted": d["formatted"],
                "itu_band": info["itu_band"],
                "category": info["primary"]["category"],
                "band_name": info["primary"]["name"],
                "spot_title": info["spot"]["title"] if info["spot"] else "",
                "spot_note": info["spot"]["note"] if info["spot"] else "",
                "likely_sources": info["likely_sources"],
                "color": info["primary"]["color"],
                "license": info["primary"]["license"],
                "mod_guess": d["mod_guess"],
                "wavelength_m": info["wavelength_m"],
                "rssi": d["rssi"],
                "avg_dbm": d["avg_dbm"],
                "peak_dbm": d["peak_dbm"],
                "snr": d["snr"],
                "bw_khz": d["bw_khz"],
                "hits": d["hits"],
                "age": round(now - d["last"], 1),
                "seen_for": round(now - d["first"]),
                "hist": list(d["hist"]),
            })
        return {
            "capabilities": self.capabilities(),
            "error": self.error,
            "paused": self.paused,
            "start_mhz": self.start_mhz,
            "end_mhz": self.end_mhz,
            "bins": self.bins,
            "gain_db": self.gain_db,
            "threshold_db": self.threshold_db,
            "noise_floor": self.noise_floor,
            "sweep_count": self.sweep_count,
            "last_update": self.last_update,
            "spectrum": self.spectrum,
            "peak_hold": self.peak_hold,
            "bands": rf_db.bands_in_range(self.start_mhz, self.end_mhz),
            "presets": rf_db.PRESETS,
            "detections": dets,
            "recent_events": [
                {**e, "age": round(now - e["time"], 1)} for e in self.recent_events
            ][:15],
        }
