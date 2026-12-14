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
