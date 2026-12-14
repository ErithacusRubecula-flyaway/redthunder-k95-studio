# Live display test scripts (2026-12-14)

Scripts used for the live-display investigation of the RedThunder K95 screen. Results: [`RESEARCH.md`](../../RESEARCH.md) and [`PROTOCOL.md`](../../PROTOCOL.md) §4.3–§5.
USB cable mode only. No reset, no firmware flashing. Run at your own risk.

| Script | What it does | Result |
|---|---|---|
| `probe_0x0b.py [s]` | `0x0B` every 2 s with changing CPU value | only the clock is shown |
| `probe_odm52.py time HH MM \| sys [s] \| resync` | ODM command 52 inside a `0x0C` block | clock freezes (menu GIF → Time recovers), values not applied |
| `probe_wu04.py` | ODM system info as the `0x04` window, with backup and restore of the LED profile | nothing on screen |
| `probe_partial0c.py` | 4 `0x0C` packets without `0x0D` start | written silently, visible only after reloading the view; rest of the 4 KB sector turns white |
| `probe_commit.py` | 8 packets (one sector) + only `0x0D` commit | **view reloads instantly, no loading screen** |
| `probe_series.py` | 3 colour changes + 3 commits without data, with timing | reliable; 72 ms/packet, 91 ms/commit, no flicker |
| `probe_0x0e.py` | `0x0E` with zeros | local "unknown" reply like `0x07`/`0x09` |
| `probe_0x0b_flicker.py` | `0x0B` bytes 11–13 / param one at a time, with beeps | no visible effect |
| `probe_gifidx.py` | commit `gif_idx 1`, then 0 | same image; commit switches to the GIF view |

The partial-update scripts overwrite parts of frame 0 of the stored GIF.
