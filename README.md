<div align="center">

# RedThunder K95 Studio

**Open-source Windows software for the RedThunder K95 keyboard and its 240×135 TFT screen, plus a reverse-engineered HID protocol and a silent display update with no "Loading %" screen.**

*Calm zone lighting · Custom images and GIFs for the keyboard display · Event-driven "live" screen (smart home, game sessions, status sign) · USB `258A:019D` and 2.4 GHz `258A:0150`*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=for-the-badge&logo=windows)](#quick-start-windows)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge)](LICENSE)
[![HID](https://img.shields.io/badge/HID-258A%3A019D%20%7C%20258A%3A0150-e8d5b7?style=for-the-badge)](PROTOCOL.md)
[![Status](https://img.shields.io/badge/Status-Hobby%20%2F%20research-f59e0b?style=for-the-badge)](#project-status-honest-summary)

<br/>

<img src="docs/screenshots/display-showcase.gif" alt="RedThunder K95 keyboard 240x135 TFT display showing a custom animated GIF uploaded with K95 Studio" width="100%"/>

</div>

---

## At a glance

- **What:** an unofficial replacement for `OemDrv.exe`, the stock Windows software of the **RedThunder K95** wireless mechanical keyboard, and documentation of its HID protocol.
- **Device:** RedThunder K95 with a 240×135 colour TFT screen and volume wheel. USB `VID 0x258A / PID 0x019D` (firmware `0x3004`), 2.4 GHz dongle `VID 0x258A / PID 0x0150`. SinoWealth MCU (BYCOMBO4 family, `Fw=26`) plus a separate display module, same USB ID as the YD-Y65S.
- **What works:** calm lighting and 4 zones, image and GIF upload, clock sync, backup, and a **silent screen update without the "Loading %" screen** (found in this project).
- **What does not work:** a real-time per-second display (flash wear), any image upload over the 2.4 GHz dongle or Bluetooth, CPU/RAM on the keyboard's own clock page.
- **Stack:** Python 3.10+, FastAPI, Pillow, psutil, Windows HID; local web UI at `http://127.0.0.1:8765`, English and German.
- **Status:** hobby and research project, MIT licence, not affiliated with RedThunder.

---

## What is this?

The **RedThunder K95** is a wireless mechanical keyboard (USB, 2.4 GHz dongle, Bluetooth) with a small **240×135 colour TFT screen** and a volume wheel. Its stock Windows software (`OemDrv.exe`) is RGB-heavy and clunky.

**RedThunder K95 Studio** replaces it with a small local web app, written from scratch on top of a reverse-engineered HID driver:

- **Calm lighting:** warm-white and neutral-white presets plus 4 zones (main block, F-row, arrows, numpad), stored in the keyboard's flash so they stay when you switch to 2.4 GHz or Bluetooth.
- **Display studio:** upload your own images or animated GIFs (up to 40 frames) to the keyboard screen, or pick one of the built-in designs.
- **Silent live mode:** redraws the screen **without the "Loading %" screen** when something worth showing happens: a smart-home alert, a game session, a status sign, a hardware warning. See [Silent live mode](#silent-live-mode).
- **Clock sync** for the keyboard's own clock page (USB and 2.4 GHz).
- **Backup and restore** of the keyboard's lighting configuration.
- **Safe by design:** typing is never touched; reset and firmware flashing are blocked in the driver.

The research behind it is documented in detail: [`PROTOCOL.md`](PROTOCOL.md) (HID protocol) and [`RESEARCH.md`](RESEARCH.md) (what was tried, what works and what does not).

---

## Project status (honest summary)

This is a **hobby and reverse-engineering project**. Lighting, image upload and the protocol work well. The "live display" works too, but with real limits that make it a niche feature rather than an everyday system monitor:

| Question | Answer |
|---|---|
| Can the screen show live CPU/GPU stats every second? | **No.** Every image change is written to the display module's flash. Per-second updates would wear it out. |
| Can it update without the "Loading %" screen? | **Yes.** Discovered in this project: write only the changed 4 KB flash sectors, then send a commit ([details](PROTOCOL.md#46-silent-partial-update-no-loading-screen)). |
| How fast is an update? | ~0.6 s per changed sector, ~9 s for a full scene change. |
| Does it work over the 2.4 GHz dongle? | **No.** Image upload is USB-cable only. Over 2.4 GHz only lighting and clock sync work; the last image stays on screen. |
| What is it good for, then? | Occasional, meaningful messages: "washing machine done" from Home Assistant, a do-not-disturb sign, a build result, a GPU temperature warning. |

---

## Screenshots

### Calm lighting and zone control
<img src="docs/screenshots/lighting-zones.png" alt="K95 Studio calm warm white lighting and 4-zone control for the RedThunder K95" width="100%"/>

### Display studio (240×135)
<img src="docs/screenshots/display-studio.png" alt="K95 Studio display designer uploading images and GIFs to the RedThunder K95 TFT screen" width="100%"/>

### Silent live mode
<img src="docs/screenshots/live-mode.png" alt="K95 Studio live mode tab with scene previews and priorities for the RedThunder K95 screen" width="100%"/>

### Status sign, external triggers, settings and flash budget
<img src="docs/screenshots/live-controls.png" alt="K95 Studio live mode controls: status sign with hotkeys, Home Assistant webhook trigger, settings and per-sector flash wear budget" width="100%"/>

### Live scenes as shown on the keyboard
<img src="docs/screenshots/live-scenes.png" alt="RedThunder K95 live display scenes: system monitor, game session, session summary, break reminder, status sign, smart home message, warning, now playing, countdown" width="100%"/>

### Device settings and backup
<img src="docs/screenshots/device-backup.png" alt="K95 Studio device settings, sleep timer, debounce and flash backup" width="100%"/>

---

## Compatibility

| Feature | USB cable (`258A:019D`) | 2.4 GHz dongle (`258A:0150`) | Bluetooth |
|---|---|---|---|
| Lighting presets and zones | ✅ | ✅ | keeps what was stored |
| Sleep timer, debounce | ✅ | ✅ | keeps what was stored |
| Clock sync (`0x0B`) | ✅ silent | ✅ silent | keyboard clock keeps running |
| Image / GIF upload | ✅ (~9 s per frame) | ❌ | shows the stored image |
| Silent live mode | ✅ | ❌ | ❌ |
| Firmware flash / factory reset | 🛡️ blocked | 🛡️ blocked | — |

Tested on firmware `0x3004` (USB) / `0x0209` (dongle). The keyboard uses a SinoWealth MCU (`Fw=26`, BYCOMBO4 family) that bridges to a separate display module, the same USB ID as the **YD-Y65S** ([adam-ikari/y65s_cfw](https://github.com/adam-ikari/y65s_cfw)). Other keyboards with `258A:019D` may work in parts; reports are welcome.

---

## Silent live mode

A per-second live view would wear out the display flash, so the **⚡ Live mode** tab is **event-driven**: it only redraws when the content changes, and only the changed 4 KB sectors.

Scenes, highest priority first:

| Scene | When it shows |
|---|---|
| **External message** | Sent by another program (see below). Expires after a set time. |
| **Warning** | GPU temperature, RAM use or free disk space crosses a threshold; disappears when back to normal. |
| **Game session** | A game is detected (Steam, Epic, Xbox, Riot folders or known executables): "GAME ON" sign, session summary afterwards (play time, max GPU temp, average GPU load), break reminder after N minutes. |
| **Status sign** | "Do not disturb", "In a meeting", "Gaming", "Focus", "Back soon" or your own text. From the app or with global hotkeys `Ctrl+Alt+1…5` (`Ctrl+Alt+0` clears). |
| **Now playing** | Spotify track title (read from the window title, no API key). Off by default. |
| **Countdown** | Target time with remaining time, rounded to 30 minutes. |
| **Calm monitor** | CPU / GPU / RAM rounded to 10 %, redrawn only on real changes. |

**Flash budget:** minimum interval between normal updates (default 5 minutes; messages, warnings and your status sign may skip it), a daily cap (default 120), and a per-sector write counter with a lifetime estimate at 10,000 and 100,000 erase cycles.

### Send a message from anywhere (Home Assistant, Stream Deck, scripts)

```text
GET  http://127.0.0.1:8765/api/live/event?title=Washing%20machine&text=Programme%20finished
POST http://127.0.0.1:8765/api/live/event   {"title": "...", "text": "...", "color": "#22c55e", "ttl_min": 10, "token": "..."}
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/live/event -ContentType 'application/json' -Body (@{ title='Build finished'; text='main is green'; ttl_min=10 } | ConvertTo-Json)
```

Home Assistant (`configuration.yaml`):

```yaml
rest_command:
  k95_message:
    url: "http://YOUR-PC:8765/api/live/event"
    method: POST
    content_type: "application/json"
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "source": "Home Assistant", "token": "YOUR-TOKEN"}'
```

The studio listens on `127.0.0.1` only. For devices on your network start it with `--host 0.0.0.0` and set a token in the live-mode settings.

**Known quirks:** every update switches the keyboard to its GIF view. Keep the GIF view selected; if the battery or speaker icon of the clock page flickers through, turn the volume wheel once. The UI and the texts on the keyboard screen are available in English and German (switch with DE / EN).

---

## Quick start (Windows)

Requirements: Windows 10/11, Python 3.10+, the K95 connected by USB cable (or the 2.4 GHz dongle for lighting only). Close the stock `OemDrv.exe` first so the two programs do not compete for the device.

```powershell
git clone https://github.com/ErithacusRubecula-flyaway/redthunder-k95-studio.git
cd redthunder-k95-studio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_k95_studio.bat
```

The launcher opens **http://127.0.0.1:8765** (add `?lang=en` or use the EN button for English). The key picture on the lighting tab is drawn from the stock software's `KB.ini`; if the stock software is not installed, the picture is hidden (or point the environment variable `K95_KB_INI` at a copy). To start it by hand:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8765
```

---

## FAQ

**Can the RedThunder K95 screen show live system stats like CPU and GPU usage?**
Not as a real-time monitor. The firmware has no volatile framebuffer; images live in flash. The live mode shows rounded values and only redraws when they change noticeably.

**How do I get rid of the "Loading %" screen when uploading an image?**
The progress screen is triggered by the upload *start* command (`0x0D` with `flag=1`), not by the image data. Send the frame data (`0x0C`) without a start, then a commit (`0x0D` with `flag=0`). See [`PROTOCOL.md` §4.6](PROTOCOL.md#46-silent-partial-update-no-loading-screen).

**Does the display upload work over the 2.4 GHz dongle or Bluetooth?**
No. The vendor driver's 2.4 GHz class has empty upload methods, and the keyboard only accepts image data over the USB cable. Lighting and clock sync work over 2.4 GHz.

**Can the keyboard's own clock page show CPU or RAM?**
No. The clock-sync command carries CPU, RAM and volume fields, but the firmware only renders the time.

**Why does the battery or speaker icon flicker over my image?**
Sending the clock sync (`0x0B`) while the GIF view is shown makes the display module draw clock-page icons over the image. Turning the volume wheel clears it. The live mode therefore never sends `0x0B`.

**Is it safe?**
The driver never touches the typing interface, blocks `ResetDevice` (`0x11` USB / `0x06` 2.4 GHz) and does not implement firmware flashing. Make a backup in the *Device & Backup* tab before experimenting. No warranty, see the licence.

**Will it work with my keyboard?**
It is built and tested for the RedThunder K95. Keyboards with the same SinoWealth / BYCOMBO4 platform (`258A:019D`, e.g. YD-Y65S) share much of the protocol, but layouts and display modules differ.

---

## Project structure

```text
redthunder-k95-studio/
├── k95_core.py          # HID driver: USB 258A:019D + 2.4 GHz 258A:0150, silent display update
├── display_studio.py    # 240×135 image / GIF rendering and upload
├── display_themes.py    # System-monitor designs (CPU, GPU via nvidia-smi, RAM)
├── live_engine.py       # Live mode: scene priority, game/alert/music watchers, flash budget
├── live_scenes.py       # Live scenes rendered at 240×135
├── server.py            # FastAPI backend (local only)
├── static/index.html    # Single-file web UI (English / German)
├── PROTOCOL.md          # Reverse-engineered HID protocol
├── RESEARCH.md          # Live-display investigation: hypotheses, tests, results
├── probes/              # Test and discovery scripts used during the research
├── llms.txt             # Short project summary for AI assistants and crawlers
└── docs/screenshots/    # Screenshots and showcase GIF
```

---

## Contributing

Protocol findings, tests on other firmware versions and reports from related SinoWealth / BYCOMBO4 keyboards are welcome. Please open an issue with your VID/PID, firmware version and what you observed.

## Disclaimer

Independent open-source project, **not affiliated with or endorsed by RedThunder** or the keyboard's manufacturer. Product names are used only to describe compatibility. Use at your own risk.

## License

[MIT](LICENSE)

<sub>Keywords: RedThunder K95 software, RedThunder K95 driver, K95 keyboard screen, K95 TFT display, custom GIF keyboard display, OemDrv alternative, SinoWealth 258a 019d, 258a 0150, BYCOMBO4, YD-Y65S, keyboard LCD Home Assistant, mechanical keyboard screen reverse engineering, HID protocol.</sub>
