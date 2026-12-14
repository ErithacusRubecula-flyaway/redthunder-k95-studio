# RedThunder K95 — Reverse-Engineered HID Protocol (`PROTOCOL.md`)

> Verified on real **RedThunder K95** hardware (Controller: SinoWealth / BYCOMBO4, `Fw=26`).

## 1. Dual-Transport Architecture

Depending on the physical 3-way switch on the keyboard, the RedThunder K95 exposes **two completely different HID protocols** (even when the USB cable is plugged in for charging while switched to 2.4 GHz):

| Property | **USB Wired (`CDevG5KB`)** | **2.4 GHz Dongle (`CDev3632`)** | **Bluetooth** |
|---|---|---|---|
| **VID / PID** | `0x258A / 0x019D` | `0x258A / 0x0150` | Standard BT HID |
| **HID Interface** | `UsagePage 0xFF02 / Usage 0x0002` | `UsagePage 0xFF02 / Usage 0x0002` | — |
| **Report Sizes** | Feature: `520 B`, Input: `8 B` | Input: `20 B`, Output: `20 B` | — |
| **Report ID** | `0x09` | `0x13` | — |
| **Payload per Packet** | `512 B` | `14 B` + 8-bit sum checksum in byte `19` | — |
| **Read / Write LED Config (128 B, magic `5AA5`)** | `0x84` / `0x04` | `0x44` / `0x04` | Reads Flash |
| **Read / Write Custom RGB (`SetGame`, 378 B planar)** | `0x86` / `0x06` | `0x42` / `0x02` | Reads Flash |
| **Set LED RGB Table** | `0x0A` | `0x09` | Reads Flash |
| **Silent Clock Sync (`SetScreenParam`, 14 B)** | `0x0B` | `0x0B` | Local RTC |
| **TFT Display Upload (240×135 RGB565 BE)** | `0x0D` (`SetGIFParam`) + `0x0C` (`Page`) | Not supported | Plays from Flash |
| **ResetDevice (HARD-BLOCKED)** | `0x11` | `0x06` *(collides with Wired `0x06`!)* | — |

---

## 2. Critical Safety Notes

1. **Command Collision Warning (`0x06`):**
   - On **USB Wired (`0x019D`)**, `0x06` is `SetGame` (Custom RGB).
   - On **2.4 GHz Wireless (`0x0150`)**, `0x06` is **`ResetDevice`**!
   - Never send wired command IDs over the wireless transport. `k95_core.py` enforces strict per-transport command allowlists.
2. **Firmware Flashing & Bootloader:**
   - Intentionally **not implemented** and hard-blocked to prevent bricking the keyboard.

---

## 3. Custom RGB Format (`SetGame` — 378 Bytes)

- Planar layout: `126 bytes R` + `126 bytes G` + `126 bytes B`.
- Written directly to onboard Flash so custom calm white / zone lighting persists across **USB**, **2.4 GHz**, and **Bluetooth** on other computers.
- Active mode is controlled via LED Config (`0x04`):
  - Byte `9`: `1` = Custom RGB active, `0` = Built-in HW effect
  - Byte `10`: HW Mode ID (`21` for Custom RGB, `1..18` for built-in effects)
  - Bytes `0x3A + mode_index * 2`: Brightness (`0x00, 0x04, 0x08, 0x0C, 0x10`) & Speed/Color slot

---

## 4. 240×135 TFT Display Protocol (USB Wired Only)

### 4.1 `0x0D` — `SetGIFParam` (5-byte payload, little-endian `<BHH`)
- **Byte 0:** `((flag & 0x03) << 6) | (gif_idx & 0x3F)`
  - `flag = 1` (`0x40`): **Start upload** (triggers firmware `Loading 0%` screen)
  - `flag = 0` (`0x00`): **Commit upload** (switches display to uploaded frames)
  - `flag = 2` (`0x80`): **Abort upload**
- **Bytes 1–2 (`uint16`):** Total frame count (`1..40`)
- **Bytes 3–4 (`uint16`):** Frame delay in milliseconds (`40..5000`)

### 4.2 `0x0C` — `AccessData_Page` (Frame Data)
- Image format: **240×135 RGB565 Big-Endian** (`64,800 bytes` per frame = `127` packets of `512 B`).
- Header bytes: `[0x09, 0x0C, 0x00, frame_idx, pkt_idx, 0x00, chunk_lo, chunk_hi]`.
- Wait for `8 B` Input Report ACK after each packet (`~9.1 s` per frame).

### 4.3 `0x0B` — `SetScreenParam` (Silent Clock Sync, 14 Bytes)
- Works silently on **both USB Wired and 2.4 GHz** with **zero** `Loading %` screen.
- Payload (`<BBBHBBBBBB3x`): `vol_pct, cpu_pct, ram_pct, year, month, day, hour, minute, second, dow`.
- Payload builder confirmed in `OemDrv.exe` (`0x468c30`): wired pads to 20 B, 2.4 GHz uses 15 B. `dow`: Sunday = 0.
- Only the **clock** is shown by the firmware. `cpu_pct`, `ram_pct` and `vol_pct` are accepted but **never rendered** (tested 240 s with changing values, 2026-12-14). The "CPU"/"RAM" numbers on screen come from the uploaded GIF.

### 4.4 Other wired commands found in `OemDrv.exe` (2026-12-14)
- `0x0E` — "Set light bar music data" (2.4 GHz: `0x8E`). LED music bar, **not** the screen.
- Complete CDevG5KB write list: `0x03` keymap, `0x04` LED config, `0x05` macros, `0x06` SetGame, `0x08` live RGB, `0x0A` RGB table, `0x0B` SetScreenParam, `0x0C` page data, `0x0D` SetGIFParam, `0x0E` music bar, `0x11` Reset (**never send**). Reads: `0x83/0x84/0x85/0x86/0x8A`.
- **There is no volatile framebuffer / live-screen command** in the vendor software.

### 4.5 `0x04` firmware rewrite rule
- When the 128 B LED profile has `cfg[9] == 1` (per-key custom), the firmware stores `cfg[10] = 0x13` on write, whatever was sent.

### 4.6 Silent partial update (no `Loading %` screen) — verified 2026-12-14
The `Loading %` screen is triggered **only by `0x0D` start (`flag=1`)**, not by the frame data.
1. Send `0x0C` packets for `frame_idx = 0` **without** a preceding `0x0D` start. The module accepts them (ACK `09 0a 06 01 <pkt> ...`, the packet index is echoed; the first ACK after idle may be a stale one) in ~72 ms per packet and writes them to flash. The screen does not change yet.
2. Send **only** `0x0D` commit (`flag=0`, `gif_idx 0`, `frame_num 1`, `delay 120`). ACK after ~90 ms; the GIF view **reloads immediately**, no `Loading %` screen.
- **Flash erases in 4 KB sectors = 8 packets** (2048 px ≈ 8.5 rows). Writing fewer packets of a sector leaves the rest erased (white, `0xFFFF`). Always rewrite whole 8-packet groups (packets `8n..8n+7`; frame 0 starts on a sector boundary).
- Without the commit, written data only appears after leaving and re-entering the GIF view.
- Full frame (127 packets) ≈ 9 s silent; one 8-packet sector ≈ 0.6 s; commit ≈ 91 ms (same with or without new data, no flicker when nothing changed).
- Repeated 2× with 3 colour changes each (2026-12-14): reliable.
- **Flash wear** limits the interval (typical NOR ≈ 100k erase cycles per sector): 1/min ≈ 2 months, 1/5 min ≈ 1 year, 1/10 min ≈ 2 years per sector. Skip updates when nothing changed.
- Tested only on a 1-frame GIF in slot 0, FW 0x3004.

## 5. Two-Chip Architecture & ODM Display Module (tested, no live display)
- Same USB ID as the YD-Y65S (`258a:019d`), researched in [adam-ikari/y65s_cfw](https://github.com/adam-ikari/y65s_cfw): the SinoWealth MCU only bridges; a separate module SoC renders the TFT. Records `0x0B/0x0C/0x0D` are forwarded as a 520 B block, `0x04` as module cmd `0x52` (128 B window).
- The module speaks the ODM "driveall" protocol (`AA <cmd> <len> <addr_lo> <addr_hi> 00 <isLast> 00` + data). ODM cmd 52 `SET_TEMPORARY_COMMAND_DATA` carries TFT time (`5A 01 5A yy mm dd hh mi ss wd`) and system info (24 B: `[6]=5A`, `[12..20]` = CPU %, CPU °C, GPU %, GPU °C, temp, max, min, weather 0–23, humidity).
- **Tested on the K95 (FW 0x3004), 2026-12-14:**
  - ODM cmd 52 time packet inside a `0x0C` block: ACK `09 0a 06 01 18 ...`, display clock **freezes** (module waits for stream data). Recovered by switching Menu → GIF → Time. Time not applied.
  - ODM system-info packet as the `0x04` 128 B window (with `5A A5` marker kept): ACK OK, **nothing on screen**. Profile restored byte-exact afterwards.
- **Conclusion:** the ODM telemetry packets are not rendered. The working silent path is the partial `0x0C` update + `0x0D` commit (§4.6).
- Never send ODM 15 (factory reset), 79 (flash download) or 128–134 (OTA).
