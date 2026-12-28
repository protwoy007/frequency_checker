"""
RF Frequency Allocation & Source Identification Database.

Covers 3 kHz (VLF) to 60 GHz (EHF / mmWave) with typical real-world sources,
common modulations, bandwidths, and license/category tags so any detected
frequency can be mapped to the devices or services it could come from.
"""
from __future__ import annotations

# (low_mhz, high_mhz, name, category, sources, modulation, license_info, color)
BAND_ALLOCATIONS: list[tuple] = [
    # VLF / LF / MF / HF
    (0.003, 0.030, "VLF Submarine & Time Signals", "Utility",
     ["Submarine comms", "Navigation beacons", "Lightning/atmospheric noise"], "CW / FSK", "Government", "#64748b"),
    (0.030, 0.300, "LF Time, RFID & Beacons", "Utility",
     ["125 kHz RFID keycards / pet microchips", "Atomic clock time stations (DCF77/WWVB)", "Marine/aero NDB beacons", "Power-line comms"], "ASK / OOK / CW", "Mixed", "#64748b"),
    (0.300, 0.530, "MF Maritime & Aero Beacons", "Navigation",
     ["Non-directional beacons (NDB)", "Marine distress/NAVTEX (490/518 kHz)", "AM induction loops"], "CW / FSK", "Licensed", "#0284c7"),
    (0.530, 1.710, "AM Radio Broadcast", "Broadcast",
     ["Local & regional AM radio stations", "Traffic/news/talk broadcasters"], "AM", "Licensed", "#16a34a"),
    (1.800, 2.000, "160m Amateur Radio", "Amateur",
     ["Ham radio operators", "Nighttime regional voice/CW"], "SSB / CW / FT8", "Ham license", "#9333ea"),
    (2.300, 26.100, "Shortwave / HF Broadcast & Utility", "Broadcast",
     ["International shortwave radio", "Long-range aviation/marine HF", "Numbers/weather fax stations", "Over-the-horizon radar"], "AM / SSB / Digital", "Mixed", "#16a34a"),
    (3.500, 4.000, "80m Amateur Radio", "Amateur",
     ["Ham radio operators", "Regional nets & digital modes"], "SSB / CW / FT8", "Ham license", "#9333ea"),
    (7.000, 7.300, "40m Amateur Radio", "Amateur",
     ["Ham radio operators", "Worldwide HF contacts"], "SSB / CW / FT8", "Ham license", "#9333ea"),
    (13.553, 13.567, "13.56 MHz NFC / HF RFID", "ISM / Short-range",
     ["NFC smartphones & payment cards", "Hotel keycards & access badges", "Library/transit smart cards"], "ASK / ISO 14443", "License-free ISM", "#d97706"),
    (14.000, 14.350, "20m Amateur Radio", "Amateur",
     ["Ham radio operators", "Daytime long-distance DX"], "SSB / CW / FT8", "Ham license", "#9333ea"),
    (26.965, 27.405, "CB Radio (27 MHz)", "Personal Radio",
     ["Truckers & road CB radios", "RC toys & cheap walkie-talkies", "Industrial remote controls"], "AM / FM / SSB", "License-free", "#0891b2"),
    (28.000, 29.700, "10m Amateur Radio", "Amateur",
     ["Ham radio operators", "FM repeaters & beacons"], "SSB / FM / CW", "Ham license", "#9333ea"),

    # VHF Low (30 - 174 MHz)
    (30.000, 50.000, "VHF Low Band (Cordless / LMR)", "Land Mobile",
     ["Older cordless phones", "Baby monitors", "Military / forestry / utility radios", "Radio microphones"], "NFM / AM", "Mixed", "#0891b2"),
    (50.000, 54.000, "6m Amateur Radio", "Amateur",
     ["Ham radio operators", "Sporadic-E DX & repeaters"], "SSB / FM / CW", "Ham license", "#9333ea"),
    (54.000, 88.000, "VHF Low TV / Wireless Mic", "Broadcast",
     ["Digital TV (Channels 2-6)", "Wireless microphones / intercoms"], "ATSC / DVB-T / FM", "Licensed", "#16a34a"),
    (72.000, 76.000, "RC Model & Hearing Assist", "ISM / Short-range",
     ["RC airplanes & cars", "Assistive listening systems", "Paging links"], "FM / PPM", "License-free", "#d97706"),
    (87.500, 108.000, "FM Radio Broadcast", "Broadcast",
     ["Local commercial/public FM radio stations", "Car FM transmitters", "RDS traffic/station metadata"], "WFM (200 kHz)", "Licensed", "#16a34a"),
    (108.000, 117.975, "Aviation Navigation (VOR/ILS)", "Aviation",
     ["Airport ILS localizers", "VOR navigation beacons", "Airport weather broadcasts"], "AM / Tone", "Aviation", "#2563eb"),
    (118.000, 137.000, "Aviation Voice (Airband)", "Aviation",
     ["Air traffic control (ATC) towers", "Commercial & private aircraft pilots", "ACARS digital flight messages (131.55 MHz)", "ATIS airport weather"], "AM (25/8.33 kHz)", "Aviation", "#2563eb"),
    (137.000, 138.000, "Weather Satellites (NOAA/METEOR)", "Satellite",
     ["NOAA APT weather satellites", "METEOR LRPT weather images", "Orbcomm satellite beacons"], "FM / QPSK", "Satellite", "#4f46e5"),
    (138.000, 144.000, "Military & Land Mobile VHF", "Government",
     ["Military air/ground", "Emergency/government services", "Pager links"], "AM / NFM / Digital", "Restricted", "#dc2626"),
    (144.000, 148.000, "2m Amateur Radio", "Amateur",
     ["Local ham radio repeaters", "APRS packet tracking (144.39/144.80 MHz)", "ISS Space Station downlink (145.80 MHz)"], "NFM / AFSK / SSB", "Ham license", "#9333ea"),
    (148.000, 156.000, "VHF Business / Public Safety / Paging", "Land Mobile",
     ["Police, fire & EMS dispatch", "Taxi/delivery/security radios", "POCSAG/FLEX pagers (152-158 MHz)", "MURS license-free walkie-talkies (151-154 MHz)"], "NFM / FSK / P25", "Licensed / Mixed", "#dc2626"),
    (156.000, 162.025, "Marine VHF & AIS", "Maritime",
     ["Ships, boats & coast guard", "Harbor/port operations", "AIS vessel tracking transponders (161.975 / 162.025 MHz)"], "NFM / GMSK", "Maritime", "#0284c7"),
    (162.400, 162.550, "NOAA Weather Radio", "Weather",
     ["Continuous weather forecast & alert transmitters", "SAME emergency alerts"], "NFM", "Public broadcast", "#0d9488"),
    (162.550, 174.000, "VHF Public Safety / Rail / Utility", "Land Mobile",
     ["Railway communications", "Water/power utility telemetry", "Federal/emergency radios", "Wireless microphones"], "NFM / P25 / DMR", "Licensed", "#dc2626"),

    # VHF High / UHF Low (174 - 512 MHz)
    (174.000, 240.000, "VHF High TV & DAB+ Digital Radio", "Broadcast",
     ["Digital TV (DVB-T / ATSC)", "DAB / DAB+ digital radio (174-240 MHz)", "Stage wireless mics"], "OFDM / DQPSK", "Licensed", "#16a34a"),
    (225.000, 400.000, "UHF Military Air & Satcom", "Government",
     ["Military aircraft ATC", "FLTSATCOM / UFO satellite downlinks", "Search & rescue beacons"], "AM / FM / Digital", "Restricted", "#dc2626"),
    (310.000, 320.000, "315 MHz ISM (Key Fobs / TPMS)", "ISM / Short-range",
     ["Car key fobs (North America/Asia)", "Tire pressure sensors (TPMS)", "Garage door openers", "Home alarm/door sensors"], "ASK / OOK / FSK", "License-free ISM", "#d97706"),
    (400.000, 406.000, "Weather Balloons & Medical Implants", "Utility",
     ["Radiosonde weather balloons (400-406 MHz)", "MedRadio medical telemetry", "COSPAS-SARSAT emergency beacons (406 MHz)"], "FSK / GFSK", "Protected", "#0d9488"),
    (406.100, 430.000, "UHF Public Safety / TETRA / Trunked", "Land Mobile",
     ["Police, fire & EMS (TETRA / P25 / DMR)", "Airport ground crews", "Security & industrial radios"], "TETRA / P25 / NFM", "Licensed", "#dc2626"),
    (420.000, 450.000, "70cm Amateur Radio", "Amateur",
     ["Ham radio repeaters", "DMR / D-Star / Yaesu Fusion hotspots", "Amateur satellites & ATV"], "NFM / DMR / SSB", "Ham license", "#9333ea"),
    (433.050, 434.790, "433 MHz ISM (IoT / Remotes / Sensors)", "ISM / Short-range",
     ["Car key fobs & remote starters", "TPMS tire pressure sensors (EU/Asia)", "Wireless weather stations & thermometers", "Garage doors, gates & smart plugs", "Wireless doorbells & home alarms"], "OOK / ASK / FSK / LoRa", "License-free ISM", "#d97706"),
    (446.000, 446.200, "PMR446 Walkie-Talkies", "Personal Radio",
     ["License-free consumer walkie-talkies (EU/Asia)", "Construction, retail & hiking radios"], "NFM / DMR", "License-free", "#0891b2"),
    (450.000, 470.000, "UHF Business / FRS / GMRS / Rail", "Land Mobile",
     ["FRS/GMRS family walkie-talkies (462/467 MHz US)", "Business two-way radios (DMR/NXDN)", "Railway telemetry & hotel/mall staff", "POCSAG pagers"], "NFM / DMR / P25", "Mixed", "#0891b2"),
    (470.000, 698.000, "UHF Digital TV & Wireless Mics", "Broadcast",
     ["DVB-T / DVB-T2 / ATSC digital television", "Concert & broadcast wireless microphones", "White-space devices"], "OFDM / FM", "Licensed", "#16a34a"),

    # UHF High / Cellular / ISM 868-915 (698 - 1700 MHz)
    (698.000, 824.000, "700 / 800 MHz Cellular (4G LTE / 5G)", "Cellular",
     ["4G LTE / 5G NR cell towers & phones (Bands 12/13/17/20/28)", "Public safety LTE (FirstNet)"], "OFDMA / SC-FDMA", "Carrier licensed", "#e11d48"),
    (824.000, 868.000, "850 MHz Cellular & Trunked Radio", "Cellular",
     ["Cellular 2G/3G/4G/5G (Band 5)", "Public safety 800 MHz trunked systems (P25)"], "OFDMA / CDMA / P25", "Licensed", "#e11d48"),
    (863.000, 870.000, "868 MHz ISM / LoRa (EU/Asia)", "ISM / Short-range",
     ["LoRa / LoRaWAN / Meshtastic nodes", "Z-Wave smart home (EU)", "Smart utility meters", "Wireless alarm & weather sensors", "UHF RFID readers (865-868 MHz)"], "LoRa / FSK / GFSK", "License-free ISM", "#d97706"),
    (870.000, 960.000, "900 MHz Cellular (GSM / LTE)", "Cellular",
     ["GSM-900 / UMTS / LTE Band 8 cell towers", "Mobile phones & IoT cellular modems"], "OFDMA / GMSK", "Carrier licensed", "#e11d48"),
    (902.000, 928.000, "915 MHz ISM / LoRa (Americas/Global)", "ISM / Short-range",
     ["LoRa / Meshtastic mesh radios", "Z-Wave smart home (US 908 MHz)", "Smart electric/gas/water meters (AMR)", "UHF RFID inventory scanners", "33cm ham radio & FPV drone RC (915 MHz)"], "LoRa / FSK / FHSS", "License-free ISM", "#d97706"),
    (960.000, 990.000, "Aviation DME & UAT 978 MHz", "Aviation",
     ["UAT 978 MHz aircraft ADS-B (US)", "Distance Measuring Equipment (DME)", "Airport navigation transponders"], "CPFSK / Pulse", "Aviation", "#2563eb"),
    (1025.000, 1035.000, "Aircraft Secondary Radar (1030 MHz)", "Aviation",
     ["Ground ATC radar interrogation pulses", "TCAS collision avoidance"], "Pulse / DPSK", "Aviation", "#2563eb"),
    (1085.000, 1095.000, "ADS-B Aircraft Tracking (1090 MHz)", "Aviation",
     ["Commercial & private aircraft transponders", "Live altitude, speed, callsign & GPS position"], "PPM (Mode S)", "Aviation", "#2563eb"),
    (1164.000, 1300.000, "GPS / GNSS L2 & L5 + ATC Radar", "Satellite / Nav",
     ["GPS L5 (1176 MHz), Galileo E5, BeiDou", "GPS L2 (1227 MHz)", "Long-range air traffic radar"], "CDMA / BPSK / Pulse", "Satellite", "#4f46e5"),
    (1240.000, 1300.000, "23cm Amateur Radio", "Amateur",
     ["Ham radio ATV / D-Star / repeaters", "Radar & satellite experiments"], "NFM / SSB / Digital", "Ham license", "#9333ea"),
    (1525.000, 1559.000, "Inmarsat / L-Band Satellite", "Satellite",
     ["Inmarsat maritime/aero satphones", "Aircraft ACARS satcom", "Thuraya satellite phones"], "PSK / QPSK", "Satellite", "#4f46e5"),
    (1559.000, 1610.000, "GPS / GLONASS / Galileo L1", "Satellite / Nav",
     ["GPS L1 (1575.42 MHz)", "Galileo E1, BeiDou B1", "GLONASS L1 (~1602 MHz)", "Passive navigation beacons"], "CDMA / BPSK", "Satellite", "#4f46e5"),
    (1616.000, 1626.500, "Iridium Satellite Phones", "Satellite",
     ["Iridium satellite phone & pager network", "Global emergency trackers (Garmin inReach)"], "QPSK / TDMA", "Satellite", "#4f46e5"),

    # Cellular High / 2.4 GHz / 5 GHz / 6 GHz
    (1710.000, 1880.000, "1800 MHz Cellular (GSM / LTE B3)", "Cellular",
     ["4G LTE Band 3 & GSM-1800 towers/phones", "Carrier uplink/downlink"], "OFDMA / GMSK", "Carrier licensed", "#e11d48"),
    (1880.000, 1930.000, "DECT Cordless Phones (1.9 GHz)", "Personal Radio",
     ["Home DECT cordless landline phones", "Office headsets & baby monitors"], "GFSK / TDMA", "License-free", "#0891b2"),
    (1920.000, 2170.000, "2100 MHz Cellular (3G/4G/5G B1)", "Cellular",
     ["3G UMTS / 4G LTE / 5G NR cell towers & phones"], "OFDMA / WCDMA", "Carrier licensed", "#e11d48"),
    (2300.000, 2400.000, "2.3 GHz Cellular / Amateur", "Cellular",
     ["4G LTE / 5G TDD Band 40", "WCS / satellite radio (S-band)", "13cm ham radio"], "OFDMA / TDD", "Licensed", "#e11d48"),
    (2400.000, 2483.500, "2.4 GHz ISM (Wi-Fi / BLE / Zigbee)", "ISM / Wireless",
     ["Wi-Fi 2.4 GHz routers & clients", "Bluetooth & BLE devices", "Zigbee / Thread / Matter smart home", "Wireless mice, keyboards & game controllers", "Microwave ovens (leakage ~2450 MHz)", "Drones & RC transmitters", "Baby monitors & analog video senders"], "OFDM / GFSK / DSSS", "License-free ISM", "#f59e0b"),
    (2496.000, 2690.000, "2.5 / 2.6 GHz Cellular (LTE / 5G B7/B41)", "Cellular",
     ["High-capacity 4G LTE & 5G NR towers", "Mobile broadband hotspots"], "OFDMA / TDD", "Carrier licensed", "#e11d48"),
    (3300.000, 3800.000, "3.5 GHz Mid-Band 5G (C-Band)", "Cellular",
     ["5G NR towers (n77 / n78)", "Fixed wireless home internet"], "OFDMA / 5G NR", "Carrier licensed", "#e11d48"),
    (5150.000, 5895.000, "5 GHz Wi-Fi / U-NII / FPV", "ISM / Wireless",
     ["Wi-Fi 5/6/6E/7 routers & devices", "FPV racing drones (5.8 GHz)", "Wireless HDMI / video bridges", "Outdoor point-to-point links", "Weather radar (DFS bands)"], "OFDM / Analog FM", "License-free / DFS", "#f59e0b"),
    (5925.000, 7125.000, "6 GHz Wi-Fi 6E / Wi-Fi 7", "ISM / Wireless",
     ["Wi-Fi 6E & Wi-Fi 7 routers/phones/laptops", "Ultra-wide 160/320 MHz channels"], "OFDMA", "License-free", "#f59e0b"),
    (6000.000, 8500.000, "Ultra-Wideband (UWB)", "ISM / Short-range",
     ["Apple AirTag / iPhone U1/U2 precision finding", "Car digital keys", "Indoor tracking anchors"], "UWB Pulse", "License-free", "#d97706"),
    (10700.000, 12750.000, "Ku-Band Satellite (Starlink / TV)", "Satellite",
     ["Starlink user terminals & satellites", "Satellite TV dishes (DVB-S2)"], "OFDM / QPSK", "Licensed", "#4f46e5"),
    (24000.000, 29500.000, "24 GHz Radar / 28 GHz 5G mmWave", "Radar / Cellular",
     ["Car blind-spot & traffic speed radar", "Automatic door motion sensors", "5G mmWave towers (n257/n258)"], "FMCW / OFDMA", "Mixed", "#ec4899"),
    (57000.000, 71000.000, "60 GHz WiGig / Radar", "ISM / Radar",
     ["60 GHz short-range high-speed wireless", "Presence/gesture radar sensors"], "OFDM / FMCW", "License-free", "#ec4899"),
]

# Well-known exact spot frequencies for extra-precise identification
SPOT_FREQUENCIES: dict[tuple[float, float], tuple[str, str]] = {
    (108.0, 108.0): ("FM / ILS edge", "Band boundary between FM broadcast and aviation ILS"),
    (121.45, 121.55): ("Aviation Emergency (121.5 MHz)", "International aircraft distress & ELT emergency beacon frequency"),
    (131.50, 131.60): ("ACARS Data Link", "Digital text messages between aircraft and ground airlines"),
    (144.36, 144.42): ("APRS (North America)", "Amateur radio GPS position & weather packet telemetry"),
    (144.78, 144.82): ("APRS (Europe/Asia)", "Amateur radio GPS position & weather packet telemetry"),
    (145.78, 145.84): ("ISS Space Station", "International Space Station voice/packet/SSTV downlink"),
    (156.78, 156.82): ("Marine Distress Ch 16", "International maritime distress, safety & calling"),
    (161.95, 162.05): ("AIS Ship Tracking", "Automatic Identification System — live ship GPS/MMSI broadcasts"),
    (162.40, 162.55): ("NOAA Weather Radio", "Official continuous weather alerts & forecasts"),
    (314.90, 315.10): ("315 MHz Remote Key / TPMS", "Exact center for car key fobs, TPMS & garage openers"),
    (406.00, 406.10): ("406 MHz EPIRB / PLB", "Satellite emergency distress rescue beacon"),
    (433.85, 434.00): ("433.92 MHz ISM Center", "Most common worldwide frequency for key fobs, weather stations & IoT"),
    (868.00, 868.60): ("868 MHz LoRa / Alarm", "EU/Asia smart meters, LoRaWAN & wireless alarm sensors"),
    (906.80, 907.00): ("Meshtastic / LoRa US", "Popular off-grid mesh messaging channel"),
    (914.90, 915.10): ("915 MHz ISM Center", "Americas smart meters, LoRa, IoT & RC links"),
    (977.80, 978.20): ("UAT 978 MHz ADS-B", "General aviation weather/traffic ADS-B uplink/downlink"),
    (1089.8, 1090.2): ("ADS-B 1090 MHz", "Live commercial & private aircraft transponders (callsign, altitude, GPS)"),
    (1575.3, 1575.5): ("GPS L1 C/A", "Global Positioning System civilian satellite signal"),
    (2449.0, 2451.0): ("2.45 GHz Microwave / ISM", "Center of 2.4 GHz ISM band (microwave ovens, Wi-Fi, BLE)"),
}

# Scan presets for the UI
PRESETS = [
    {"id": "fm", "name": "FM Radio", "start_mhz": 87.5, "end_mhz": 108.0, "desc": "Broadcast music, news & RDS stations"},
    {"id": "air", "name": "Airband", "start_mhz": 118.0, "end_mhz": 137.0, "desc": "ATC towers, pilots & ACARS"},
    {"id": "ham2m", "name": "2m Ham", "start_mhz": 144.0, "end_mhz": 148.0, "desc": "Repeaters, APRS & ISS"},
    {"id": "marine", "name": "Marine / WX", "start_mhz": 156.0, "end_mhz": 163.0, "desc": "Ships, AIS & NOAA weather"},
    {"id": "ism433", "name": "433 MHz ISM", "start_mhz": 430.0, "end_mhz": 438.0, "desc": "Key fobs, TPMS, sensors & IoT"},
    {"id": "pmr", "name": "Walkie / UHF", "start_mhz": 445.0, "end_mhz": 470.0, "desc": "PMR446, FRS/GMRS & business radios"},
    {"id": "ism868", "name": "868/915 LoRa", "start_mhz": 863.0, "end_mhz": 928.0, "desc": "LoRa, Meshtastic, Z-Wave & smart meters"},
    {"id": "adsb", "name": "ADS-B Aircraft", "start_mhz": 1087.0, "end_mhz": 1093.0, "desc": "Live aircraft transponders (1090 MHz)"},
    {"id": "wide", "name": "Wideband Scan", "start_mhz": 88.0, "end_mhz": 1095.0, "desc": "FM, Air, Marine, 433, Cell, LoRa & ADS-B"},
    {"id": "wifi24", "name": "2.4 GHz ISM", "start_mhz": 2400.0, "end_mhz": 2483.5, "desc": "Wi-Fi, Bluetooth, Zigbee & microwaves"},
]


def band_name(freq_mhz: float) -> str:
    """Return ITU radio frequency band abbreviation."""
    if freq_mhz < 0.03:
        return "VLF"
    if freq_mhz < 0.3:
        return "LF"
    if freq_mhz < 3.0:
        return "MF"
    if freq_mhz < 30.0:
        return "HF"
    if freq_mhz < 300.0:
        return "VHF"
    if freq_mhz < 3000.0:
        return "UHF"
    if freq_mhz < 30000.0:
        return "SHF"
    return "EHF"


def format_freq(freq_mhz: float) -> str:
    if freq_mhz < 1.0:
        return f"{freq_mhz * 1000:.1f} kHz"
    if freq_mhz < 1000.0:
        return f"{freq_mhz:.3f} MHz"
    return f"{freq_mhz / 1000.0:.4f} GHz"


def identify_frequency(freq_mhz: float) -> dict:
    """Return rich identification info for any frequency in MHz."""
    matches = []
    for lo, hi, name, cat, sources, mod, lic, color in BAND_ALLOCATIONS:
        if lo <= freq_mhz <= hi:
            matches.append({
                "name": name,
                "category": cat,
                "range": f"{lo:g}–{hi:g} MHz",
                "sources": sources,
                "modulation": mod,
                "license": lic,
                "color": color,
            })

    spot = None
    for (lo, hi), (title, note) in SPOT_FREQUENCIES.items():
        if lo <= freq_mhz <= hi:
            spot = {"title": title, "note": note}
            break

    if not matches:
        primary = {
            "name": f"Unlisted / Regional {band_name(freq_mhz)} Band",
            "category": "General RF",
            "sources": ["Regional commercial/government link", "Telemetry or industrial emitter", "Harmonic / spurious emission"],
            "modulation": "Unknown",
            "license": "Check local regulator",
            "color": "#64748b",
        }
    else:
        primary = matches[0]

    return {
        "freq_mhz": round(freq_mhz, 4),
        "formatted": format_freq(freq_mhz),
        "itu_band": band_name(freq_mhz),
        "spot": spot,
        "primary": primary,
        "matches": matches,
        "likely_sources": primary["sources"],
        "wavelength_m": round(299.792458 / freq_mhz, 3) if freq_mhz > 0 else 0,
    }


def bands_in_range(start_mhz: float, end_mhz: float) -> list[dict]:
    """Return allocation bands overlapping [start_mhz, end_mhz] for chart overlays."""
    out = []
    for lo, hi, name, cat, sources, mod, lic, color in BAND_ALLOCATIONS:
        if hi >= start_mhz and lo <= end_mhz:
            out.append({
                "low": max(lo, start_mhz),
                "high": min(hi, end_mhz),
                "name": name,
                "category": cat,
                "color": color,
            })
    return out


