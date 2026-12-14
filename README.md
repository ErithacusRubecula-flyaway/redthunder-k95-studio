<div align="center">

# RedThunder K95 Studio

**Open-source, calm & reliable replacement for the stock RedThunder K95 software (`OemDrv.exe`)**  
*Dual-mode USB Wired + 2.4 GHz Wireless driver • Calm Zone Lighting • Zero-Loading 240×135 TFT Display Studio • DE / EN UI*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=for-the-badge&logo=windows)](https://github.com/felixklostermann-afk/redthunder-k95-studio)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge)](LICENSE)
[![Hardware](https://img.shields.io/badge/HID-258A%3A019D%20%7C%20258A%3A0150-e8d5b7?style=for-the-badge)](PROTOCOL.md)

<br/>

<img src="docs/screenshots/display-showcase.gif" alt="RedThunder K95 240x135 Animated Hardware GIF Showcase" width="100%"/>

*Upload once over USB → loops autonomously from onboard Flash on **USB, 2.4 GHz & Bluetooth** with **zero** "Loading %" screens.*

</div>

---

## Why RedThunder K95 Studio?

The stock vendor software (`OemDrv.exe`) for the **RedThunder K95** is clunky, aggressively RGB-focused, and unreliable when switching between **USB Wired**, **2.4 GHz Wireless**, and **Bluetooth**.

**RedThunder K95 Studio** is built from scratch on a clean, reverse-engineered dual-transport HID driver ([PROTOCOL.md](PROTOCOL.md)):

- **Calm, distraction-free lighting:** Warm-white & neutral-white presets + 4-zone control (*Main Block*, *F-Row*, *Arrow Keys*, *Numpad*) written permanently to onboard Flash — stays intact even when you switch to **Bluetooth** on another PC. All 18 flashy vendor RGB effects are neatly tucked away behind an optional toggle.
- **Zero-Loading 240×135 TFT Display Studio:** Generate & upload seamless **animated Hardware GIFs** (6 built-in themes + custom PNG/JPG/WEBP/GIF uploader up to 40 frames) or crisp static designs once over USB — then let the keyboard play them locally forever without any loading interruptions.
- **Silent Clock Sync (`0x0B`):** Syncs your exact system time to the K95's native clock screen silently over **both USB Wired and 2.4 GHz**.
- **Hot-Plug Resilient & Safe by Design:** Auto-reconnects when switching USB ↔ 2.4 GHz, includes 1-click onboard Flash Backup/Restore, and **hard-blocks** `ResetDevice` and firmware flashing so your keyboard can never be bricked.
- **Bilingual (`DE | EN`):** Instant language switcher in the header.

---

## Screenshots

### 1. Calm Lighting & Zone Control (USB + 2.4 GHz + Bluetooth Flash Persistence)
<img src="docs/screenshots/lighting-zones.png" alt="K95 Studio Lighting and Zone Control" width="100%"/>

### 2. Zero-Loading 240×135 Display Studio & Silent Clock Sync
<img src="docs/screenshots/display-studio.png" alt="K95 Studio Zero-Loading Display Studio" width="100%"/>

### 3. Device Parameters (Sleep, Debounce) & Onboard Flash Backup / Restore
<img src="docs/screenshots/device-backup.png" alt="K95 Studio Device Settings and Backups" width="100%"/>

---

## Honest Hardware Compatibility Matrix

No marketing fluff — here is exactly what the RedThunder K95 hardware supports across all three connection modes:

| Feature | **USB Wired (`258A:019D`)** | **2.4 GHz Dongle (`258A:0150`)** | **Bluetooth** | **Shows `Loading %`?** |
|---|---|---|---|---|
| **Calm White & 4-Zone Lighting** | ✅ Instant | ✅ Instant | ✅ Persists in Flash | ❌ No |
| **Sleep Timer & Debounce** | ✅ Instant | ✅ Instant | ✅ Persists in Flash | ❌ No |
| **Native Clock Sync (`0x0B`)** | ✅ Silent | ✅ Silent | ⏱️ Runs on local RTC | ❌ **No (100% silent)** |
| **Custom Static Design / Animated Hardware GIF** | ✅ One-time upload (~9 s/frame) | ✅ Loops from Flash | ✅ Loops from Flash | ⚠️ Only once during upload |
| **Firmware Flash / Factory Reset** | 🛡️ Hard-blocked | 🛡️ Hard-blocked | — | — |

> **Why no 60 FPS live CPU/RAM video stream?**  
> The K95's SinoWealth controller has no volatile pixel framebuffer over HID — every custom graphic upload (`0x0D` + `0x0C`) writes to onboard Flash and forces the firmware's own `Loading 0%..100%` screen (~9 s/frame). Therefore, K95 Studio intentionally focuses on **one-time animated Hardware GIFs / static designs** and **silent `0x0B` clock sync** for a clean, distraction-free desk experience.

---

## Visual Roadmap

```mermaid
flowchart LR
    classDef done fill:#132a1e,stroke:#22c55e,color:#e6edf3,stroke-width:2px
    classDef next fill:#2b2313,stroke:#e8d5b7,color:#e6edf3,stroke-width:2px
    classDef future fill:#161b22,stroke:#38bdf8,color:#c9d1d9,stroke-width:1.5px,stroke-dasharray: 4 3

    M1["✅ v0.1 Core Driver<br/>Dual-Mode USB + 2.4 GHz<br/>Safe HID + Backup/Restore"]:::done
    M2["✅ v0.2 Calm Lighting<br/>4-Zone Flash Control<br/>Warm/Neutral White Presets"]:::done
    M3["✅ v0.3 Display Studio<br/>Animated Hardware GIFs<br/>Silent 0x0B Clock + DE/EN"]:::done
    M4["🚧 v0.4 Keymap & Macros<br/>Standard / FN1 / FN2 / Tap<br/>Safe Macro Editor"]:::next
    M5["🚧 v0.5 Standalone .exe<br/>Native Desktop Window<br/>Windows System Tray"]:::next
    M6["🔮 v1.0 Cross-Platform<br/>Linux & macOS hidapi<br/>Community Theme Packs"]:::future

    M1 --> M2 --> M3 --> M4 --> M5 --> M6
```

| Milestone | Status | Highlights |
|---|---|---|
| **v0.1 — Dual-Mode HID Core** | ✅ Shipped | Verified `CDevG5KB` (USB `0x019D`) & `CDev3632` (2.4 GHz `0x0150`), Hot-Plug auto-reconnect, hard-blocked `ResetDevice` |
| **v0.2 — Calm Zone Lighting** | ✅ Shipped | 6 calm presets, 4-zone editor, custom profiles, Flash persistence for Bluetooth |
| **v0.3 — Zero-Loading Display Studio** | ✅ Shipped | 6 animated Hardware GIFs, 4 static designs, custom PNG/JPG/GIF uploader with live 240×135 preview, silent `0x0B` clock sync, DE/EN UI |
| **v0.4 — Keymap & Macro Editor** | 🚧 Planned | Read/backup/edit `Standard`, `FN1`, `FN2`, `Tap` layers (`0x03/0x83`) & Macros (`0x05/0x85`) |
| **v0.5 — Standalone `.exe` + Tray** | 🚧 Planned | 1-click Windows `.exe` release (PyInstaller + `pywebview` / System Tray, no Python required) |
| **v1.0 — Linux & macOS Support** | 🔮 Future | Cross-platform HID backend via `hidapi` + community display packs |

---

## Quick Start (Windows)

### Prerequisites
- Windows 10 / 11
- Python 3.10+
- RedThunder K95 connected via **USB Wired** or **2.4 GHz Dongle**
- Make sure the stock `OemDrv.exe` is **closed** (to avoid competing HID handles)

### Installation & Launch
```powershell
git clone https://github.com/felixklostermann-afk/redthunder-k95-studio.git
cd redthunder-k95-studio

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Launch K95 Studio (opens http://127.0.0.1:8765)
.\start_k95_studio.bat
```

Or start manually:
```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8765
```
Then open **[http://127.0.0.1:8765](http://127.0.0.1:8765)** in your browser.

---

## Silent Live Mode (event-driven display)

A true per-second live view would wear out the display flash. The **⚡ Live-Modus** tab instead rewrites the screen only when something meaningful happens, **without the `Loading %` screen** and only in the changed 4 KB flash sectors (`0x0C` without start + `0x0D` commit, see `PROTOCOL.md` §4.6). USB cable only; every update switches the keyboard to the GIF view. The keyboard's own clock view stays live.

Scenes, highest priority first:

| Scene | Trigger |
|---|---|
| External event | `POST /api/live/event` or `GET /api/live/event?title=…` (Home Assistant, Stream Deck, scripts, CI). Expires after a TTL. |
| Watchdog | GPU temperature, RAM or system drive above a threshold |
| Game session / summary / break | Game detected (Steam/Epic/Xbox/Riot paths or known exes): "GAME ON" sign, summary after playing, break reminder after N minutes |
| Status sign | "Nicht stören", "Im Meeting", … via UI or global hotkeys Ctrl+Alt+1…5 (Ctrl+Alt+0 clears) |
| Now playing | Spotify track change (window title, no extra packages) |
| Countdown | Target time, remaining time rounded to 30 min |
| Calm monitor | CPU/GPU/RAM rounded to 10 %, written only on real changes |

Flash budget: minimum interval between normal updates (default 5 min; events, alerts and manual status may skip it), daily cap (default 120), per-sector write counter with lifetime estimate. Settings and counters live in `live_settings.json` / `live_state.json` (not committed).

---

## Project Structure

```text
redthunder-k95-studio/
├── k95_core.py            # Verified dual-mode HID driver (USB 258A:019D + 2.4 GHz 258A:0150)
├── display_studio.py      # 240×135 animated Hardware-GIF & static design render engine
├── server.py              # FastAPI local backend
├── live_engine.py         # Silent live mode: scene priority, watchers, flash budget
├── live_scenes.py         # 240×135 live scenes (monitor, game, status, events, …)
├── static/index.html      # Single-file DE/EN web UI
├── start_k95_studio.bat   # 1-click Windows launcher
├── PROTOCOL.md            # Reverse-engineered SinoWealth / BYCOMBO4 HID documentation
└── docs/screenshots/      # UI screenshots & animated GIF showcase
```

---

## Safety & Disclaimer

- This project is an independent open-source driver and is **not affiliated with RedThunder**.
- Typing (`MI_00`) is never touched; `ResetDevice` (`0x11` Wired / `0x06` Wireless) and firmware flashing are **hard-blocked** in `k95_core.py`.
- Always create a 1-click backup in the **Device & Backup** tab before experimenting.

## License

Released under the [MIT License](LICENSE). Contributions, PRs, and protocol findings for related SinoWealth / BYCOMBO4 `Fw=26` keyboards are welcome!
