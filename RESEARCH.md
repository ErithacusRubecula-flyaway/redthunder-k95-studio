# RedThunder K95: Live Display Research

> **Summary.** The RedThunder K95 keyboard screen (240×135 TFT) has no live framebuffer: every image is stored in the display module's flash. The stock upload shows a "Loading %" screen for ~9 s. This project found a **silent update**: send frame data (`0x0C`) without the upload start, then only a commit (`0x0D`, `flag=0`). Only the changed 4 KB sectors need rewriting. A per-second live view is still not sensible because of flash wear, and none of this works over the 2.4 GHz dongle. All results were tested on real hardware (firmware `0x3004`) in December 2026.

Protocol details: [`PROTOCOL.md`](PROTOCOL.md). Test scripts: [`probes/live_display/`](probes/live_display/).

---

## 1. Goal

Show changing information (system stats, messages, status) on the K95 screen **without** the firmware's `Loading 0% … 100%` screen that appears on every stock image upload.

## 2. Starting point

| Fact | Detail |
|---|---|
| Device | RedThunder K95, USB `258A:019D` (FW `0x3004`), 2.4 GHz dongle `258A:0150` (FW `0x0209`), Bluetooth |
| Controller | SinoWealth MCU (BYCOMBO4 family, `Fw=26`) bridging to a separate display module SoC |
| Screen | 240×135, RGB565 big-endian, 64,800 bytes per frame |
| Stock upload | `0x0D` start → 127 × `0x0C` packets of 512 B → `0x0D` commit. ~9 s, always shows `Loading %` |
| Clock | `0x0B` (`SetScreenParam`) sets the keyboard clock silently over USB and 2.4 GHz |

## 3. Hypotheses and results

| # | Hypothesis | Method | Result |
|---|---|---|---|
| 1 | `0x0B` has hidden fields that render CPU/RAM | Disassembly of the vendor payload builder; 240 s live test with changing values; bytes 11–13 and the param byte varied | **No.** The builder packs exactly 14 known bytes. Only the clock is rendered; CPU, RAM and volume are accepted but never shown. Extra bytes have no visible effect. |
| 2 | A second GIF slot allows background upload + instant switch | Commit with `gif_idx 1` | **No.** Slot 1 shows the same image as slot 0; there is only one usable slot. |
| 3 | A volatile "live screen" command exists (like `0x08` live RGB for LEDs) | Full enumeration of the vendor driver's wired command list; probing `0x0E`, `0x07`, `0x09` | **No.** `0x0E` is the LED music bar in the vendor code but the MCU rejects it with the same local "unknown" reply as `0x07`/`0x09`. |
| 4 | The display module accepts ODM "driveall" telemetry packets (as researched for the YD-Y65S) | ODM cmd 52 time and system-info packets via `0x0C` and via the `0x04` window | **No.** Via `0x0C` the clock freezes (recovered by switching the view); via `0x04` nothing is shown. |
| 5 | The `Loading %` screen comes from the start command, not the data | `0x0C` packets without `0x0D` start, then only a `0x0D` commit | **Yes.** Data is written silently (~72 ms/packet); the commit reloads the view instantly with no loading screen. Repeated several times, reliable. |
| 6 | The main-MCU firmware hides a display command | Read-only flash dump of FW `0x3004`, compared with the published YD-Y65S `0x3003` dump | **No.** Record dispatcher (accepts `0x03…0x0D`), handlers and the module command whitelist are identical to the Y65S. Display behaviour lives in the module firmware, which cannot be read without opening the keyboard. |
| 7 | Display upload over 2.4 GHz | Vendor driver vtable analysis of the 2.4 GHz device class | **No.** The upload methods are 2-instruction stubs. Only `0x0B` (clock) works over 2.4 GHz. |

## 4. The silent update in practice

1. Render the new 240×135 frame and convert it to RGB565 big-endian.
2. Compare it with the last frame **per 4 KB sector** (8 packets of 512 B; a frame is 16 sectors, the last one partial).
3. For every changed sector send its 8 `0x0C` packets for `frame_idx 0`, **without** a `0x0D` start. Wait for each ACK (`09 0a 06 01 <pkt>`).
4. Send only the `0x0D` commit: `flag=0`, `gif_idx 0`, 1 frame, 120 ms delay.

| Measurement | Value |
|---|---|
| Per packet | ~72 ms |
| Per changed sector | ~0.6 s |
| Full frame (16 sectors) | ~9.3 s |
| Commit | 48–91 ms |
| Typical scene change in the live mode | 7–16 sectors, 4–9 s |

**Rules learned the hard way:**

- **Always write whole sectors.** Flash erases 4 KB at a time; writing only some packets of a sector leaves the rest white (`0xFFFF`).
- **The commit switches the keyboard to the GIF view**, even from the clock view. Coming from the clock view, the battery icon of the clock page can keep flickering through until the view is changed in the keyboard menu.
- **Do not send `0x0B` while the GIF view is shown.** It makes the module draw clock-page icons (battery top right, speaker bottom right) flickering over the image. Turning the volume wheel or switching the view clears it. Image updates and commits alone do not cause it.
- **A wrong `0x0D` flag byte** (flag and index swapped) can freeze the screen white; a power cycle plus a valid 1-frame upload recovers it.

## 5. Flash wear

Each update erases the changed sectors. The flash chip in the display module is unknown; typical NOR flash survives 10,000–100,000 erase cycles per sector. Lifetime is limited by the **most-written sector**, not by the total amount written.

| Updates per sector | At 10k cycles | At 100k cycles |
|---|---|---|
| 1 per minute | ~1 week | ~2 months |
| 1 per 5 minutes | ~1 month | ~1 year |
| 1 per 10 minutes | ~2 months | ~2 years |
| ~20 per day (event-driven) | ~1.4 years | ~14 years |

Consequences for the live mode in this repo:

- update only on meaningful changes, round values (10 % steps, 30-minute countdown steps);
- minimum interval between normal updates (default 5 min) and a daily cap (default 120);
- a per-sector write counter with a lifetime estimate in the UI.

A shared layout frame (static header and footer) makes scene changes faster because fewer sectors change, but it does **not** extend lifetime: the sectors holding the content are still rewritten on every update.

## 6. Other findings

- **USB cable for charging ≠ USB mode.** With the hardware switch on 2.4 GHz, the keyboard ignores writes on `PID 0x019D` even when the cable is plugged in. The driver detects the active transport.
- **Stale HID handles.** Unplugging or flipping the switch invalidates the Windows HID handle; every operation uses `close → connect → retry`.
- **Command collision.** `0x06` is `SetGame` (custom RGB) over USB but **`ResetDevice` over 2.4 GHz**. Never reuse wired command IDs on the wireless transport.
- **`0x04` rewrite rule.** With `cfg[9] == 1` (per-key custom lighting) the firmware stores `cfg[10] = 0x13`, whatever was sent.
- **LED mode IDs** are `1…18` and `21` (custom).
- **The keyboard menu** (effects, language, Home → Time/GIF) lives in firmware and cannot be renamed over HID.
- **Do not draw connection icons into the image**: the stored image stays on screen after switching to 2.4 GHz or Bluetooth and would show the wrong mode.

## 7. Conclusion

| Wanted | Possible? |
|---|---|
| Per-second live system monitor | ❌ flash wear, no framebuffer |
| Image change without "Loading %" | ✅ silent sector update + commit |
| Occasional event-driven screen (alerts, status, game session) | ✅ implemented as live mode, USB only |
| Anything on screen over 2.4 GHz / Bluetooth | ❌ (clock sync only) |
| CPU/RAM on the keyboard's own clock page | ❌ not rendered by the firmware |

The remaining unknowns sit in the display module firmware (flash chip type, module-side commands), which would require opening the keyboard and reading the module directly.

## 8. Safety rules used throughout

Never send `ResetDevice` (`0x11` USB / `0x06` 2.4 GHz); never flash firmware; never touch the typing interface (`MI_00`); never send ODM commands 15 (factory reset), 79 (flash download) or 128–134 (OTA). The firmware dump in this research was made read-only through the bootloader and is not distributed.

## References

- [adam-ikari/y65s_cfw](https://github.com/adam-ikari/y65s_cfw): YD-Y65S (same USB ID), two-chip design and ODM display protocol
- [`PROTOCOL.md`](PROTOCOL.md): command reference for USB and 2.4 GHz
