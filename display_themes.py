"""
240x135 Full-Bleed Display Themes for RedThunder K95 TFT Screen.
Supports Single-View (1 Layer) AND Adaptive Multi-Layer (3 Layers) designs:
  - Per-Core CPU (all logical cores via psutil)
  - NVIDIA GPU Utilization %, Temperature °C, VRAM GB (via nvidia-smi, cached)
  - RAM %, RAM GB, Uptime, Live Sparkline History
  - Adaptive Gaming / High-Load Trigger (auto-jumps to Zoom/Curves layer when GPU/CPU load spikes)
"""
import ctypes
import datetime
import math
import subprocess
import time
from collections import deque
from typing import Deque, Dict, List

import psutil
from PIL import Image, ImageDraw, ImageFont

W, H = 240, 135
WEEKDAYS_DE = ["MONTAG", "DIENSTAG", "MITTWOCH", "DONNERSTAG", "FREITAG", "SAMSTAG", "SONNTAG"]


class SystemTelemetry:
    def __init__(self, history_len: int = 28):
        self.cpu_history: Deque[int] = deque([10] * history_len, maxlen=history_len)
        self.ram_history: Deque[int] = deque([45] * history_len, maxlen=history_len)
        self.gpu_history: Deque[int] = deque([5] * history_len, maxlen=history_len)
        self._last_gpu_ts = 0.0
        self._gpu_cache = {"gpu_pct": 0, "gpu_temp": 0, "vram_used_gb": 0.0, "vram_total_gb": 0.0, "gpu_name": ""}
        psutil.cpu_percent(percpu=True)  # prime psutil
        self.sample()

    def _poll_gpu(self) -> Dict:
        now = time.monotonic()
        if now - self._last_gpu_ts < 2.0:
            return self._gpu_cache
        self._last_gpu_ts = now
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                timeout=1.5,
                creationflags=0x08000000,  # CREATE_NO_WINDOW
            ).decode("utf-8", "ignore").strip()
            if out:
                parts = [p.strip() for p in out.splitlines()[0].split(",")]
                if len(parts) >= 5:
                    self._gpu_cache = {
                        "gpu_name": parts[0],
                        "gpu_pct": max(0, min(100, int(float(parts[1])))),
                        "gpu_temp": int(float(parts[2])),
                        "vram_used_gb": round(float(parts[3]) / 1024.0, 1),
                        "vram_total_gb": round(float(parts[4]) / 1024.0, 1),
                    }
        except Exception:
            pass
        return self._gpu_cache

    def sample(self) -> Dict:
        cores = [int(round(c)) for c in psutil.cpu_percent(percpu=True)]
        cpu_pct = int(round(sum(cores) / max(1, len(cores))))
        vm = psutil.virtual_memory()
        ram_pct = int(round(vm.percent))
        ram_used_gb = round(vm.used / (1024 ** 3), 1)
        ram_total_gb = round(vm.total / (1024 ** 3), 1)

        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_uint64
        up_mins = int(ctypes.windll.kernel32.GetTickCount64() // 60000)
        up_h, up_m = divmod(up_mins, 60)

        gpu = self._poll_gpu()
        self.cpu_history.append(cpu_pct)
        self.ram_history.append(ram_pct)
        self.gpu_history.append(gpu["gpu_pct"])
        now = datetime.datetime.now()
        return {
            "time_hm": now.strftime("%H:%M"),
            "weekday_de": WEEKDAYS_DE[now.weekday()],
            "cpu_pct": cpu_pct,
            "cpu_cores": cores,
            "ram_pct": ram_pct,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
            "gpu_pct": gpu["gpu_pct"],
            "gpu_temp": gpu["gpu_temp"],
            "vram_used_gb": gpu["vram_used_gb"],
            "vram_total_gb": gpu["vram_total_gb"],
            "uptime_str": f"{up_h}h {up_m:02d}m",
            "cpu_history": list(self.cpu_history),
            "ram_history": list(self.ram_history),
            "gpu_history": list(self.gpu_history),
        }


THEMES = [
    # Group: adaptive (Multi-Layer! 3 Ebenen)
    {
        "id": "adaptive_studio", "group": "adaptive", "name": "Adaptive Studio Pro",
        "desc": "3 Ebenen: Top-View → 16-Core CPU → Gaming-Zoom (automatisch bei Last!)",
        "layers": [
            {"id": 0, "name": "Ebene 1: Top-View (Uhr + CPU/RAM/GPU)"},
            {"id": 1, "name": "Ebene 2: 16-Core CPU-Matrix"},
            {"id": 2, "name": "Ebene 3: High-Load / Gaming-Zoom"},
        ],
    },
    {
        "id": "gaming_hud", "group": "adaptive", "name": "Gaming Telemetry HUD",
        "desc": "3 Ebenen: Segment-HUD → 16-Core Spektrum → Große GPU/CPU-Kurven",
        "layers": [
            {"id": 0, "name": "Ebene 1: Compact GPU/CPU/RAM HUD"},
            {"id": 1, "name": "Ebene 2: 16-Core Spektrum"},
            {"id": 2, "name": "Ebene 3: Full-Screen GPU+CPU Kurven"},
        ],
    },
    # Group: system (Single-View)
    {"id": "studio_minimal",   "group": "system",   "name": "Studio Full-Bleed",  "desc": "Große Uhrzeit + breite glatte Balken für CPU & RAM",           "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "cpu_cores_single", "group": "system",   "name": "CPU 16-Core Matrix", "desc": "Alle 16 CPU-Kerne einzeln als vertikale Balken + Uhrzeit",      "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "segmented_vu",     "group": "system",   "name": "Segmented VU-Meter", "desc": "Spielerische 16-Segment-Pegelbalken im Audiostudio-Look",       "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "sparkline_pro",    "group": "system",   "name": "Live Sparkline",     "desc": "Vollbreiter Oszilloskop-Verlaufsgraph für CPU & RAM",           "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "cockpit_4",        "group": "system",   "name": "System Cockpit",     "desc": "Uhrzeit + Uptime + CPU + RAM (GB) + GPU-Temp",                  "layers": [{"id": 0, "name": "Hauptansicht"}]},
    # Group: minimal (Single-View)
    {"id": "typo_clock",       "group": "minimal",  "name": "Typo Clock Bold",    "desc": "Riesige, ruhige Uhrzeit + Wochentag – null Technik-Ballast",    "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "dual_columns",     "group": "minimal",  "name": "Vertical Pillars",   "desc": "Gestapelte Uhrzeit links + zwei hohe Füllsäulen rechts",        "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "horizon_bars",     "group": "minimal",  "name": "Horizon Scale",      "desc": "Schlanke Uhrzeit + volle 232px-Balken mit feinen Skalen-Ticks", "layers": [{"id": 0, "name": "Hauptansicht"}]},
    # Group: creative (Single-View)
    {"id": "pomodoro_focus",   "group": "creative", "name": "Deep Work Fokus",    "desc": "Ruhige Fokus-Ansicht mit 25-Min-Session-Balken & Uhrzeit",      "layers": [{"id": 0, "name": "Hauptansicht"}]},
    {"id": "zen_wave",         "group": "creative", "name": "Zen Wave Art",       "desc": "Ästhetische Minimal-Grafik + Uhrzeit (ideal für 2,4 GHz & BT)", "layers": [{"id": 0, "name": "Hauptansicht"}]},
]


def _font(size: int, bold: bool = False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    try:
        return ImageFont.truetype(name, size)
    except Exception:
        return ImageFont.load_default()


def _load_color(pct: int, base_accent: str) -> str:
    if pct >= 85:
        return "#ef4444"
    if pct >= 68:
        return "#f59e0b"
    return base_accent


def _draw_cores_matrix(d: ImageDraw.ImageDraw, stats: Dict, accent: str, show_clock: bool, show_pct: bool, gaming_style: bool = False):
    cores = stats.get("cpu_cores") or [stats["cpu_pct"]] * 8
    n = len(cores)
    hm = stats["time_hm"]
    muted = "#7b879d"

    # Header
    if show_clock:
        d.text((6, 2), hm, fill="#f8fafc", font=_font(24, bold=True))
    tag = f"CPU {n} CORES" + (f" • {stats['cpu_pct']}%" if show_pct else "")
    f_tag = _font(11, bold=True)
    tb = d.textbbox((0, 0), tag, font=f_tag)
    d.text((W - 6 - (tb[2] - tb[0]), 9), tag, fill=accent, font=f_tag)

    # Full-width vertical per-core bars (y=36..126)
    x0, y_top, y_bot = 6, 36, H - 8
    avail_w = W - 12
    gap = 2 if n >= 12 else 4
    bw = max(4, (avail_w - gap * (n - 1)) // n)
    total_w = bw * n + gap * (n - 1)
    x_start = (W - total_w) // 2

    peak_idx = max(range(n), key=lambda i: cores[i])
    for i, val in enumerate(cores):
        x = x_start + i * (bw + gap)
        d.rounded_rectangle([x, y_top, x + bw, y_bot], radius=2, fill="#111724")
        fh = max(4, int((y_bot - y_top - 2) * max(0, min(100, val)) / 100))
        if gaming_style:
            col = "#ef4444" if val >= 80 else ("#f59e0b" if val >= 55 else ("#22c55e" if i == peak_idx else accent))
        else:
            col = _load_color(val, accent)
        d.rounded_rectangle([x, y_bot - fh, x + bw, y_bot], radius=2, fill=col)
        if gaming_style and i == peak_idx:
            d.rectangle([x, y_top - 3, x + bw, y_top - 1], fill="#ffffff")


def _draw_highload_zoom(d: ImageDraw.ImageDraw, stats: Dict, accent: str, show_pct: bool, full_curves: bool = False):
    cpu, ram, gpu = stats["cpu_pct"], stats["ram_pct"], stats["gpu_pct"]
    gtemp = stats.get("gpu_temp", 0)
    muted = "#7b879d"
    ram_col = "#38bdf8"
    gpu_col = "#22c55e"

    # Top telemetry strip: GPU + Temp + CPU + RAM
    d.text((6, 3), "GPU", fill=gpu_col, font=_font(11, bold=True))
    d.text((34, 1), f"{gpu}%" if show_pct else f"{gtemp}°C", fill="#f8fafc", font=_font(16, bold=True))
    d.text((88, 3), "CPU", fill=accent, font=_font(11, bold=True))
    d.text((116, 1), f"{cpu}%", fill="#f8fafc", font=_font(16, bold=True))
    d.text((164, 3), "RAM", fill=ram_col, font=_font(11, bold=True))
    d.text((196, 1), f"{ram}%", fill="#f8fafc", font=_font(16, bold=True))

    # Big zoomed Dual Sparkline box
    gx1, gy1, gx2, gy2 = 4, 26, W - 5, H - (24 if not full_curves else 6)
    d.rounded_rectangle([gx1, gy1, gx2, gy2], radius=6, fill="#0a0f1a", outline="#1e293b", width=1)
    for frac in (0.25, 0.5, 0.75):
        yy = gy1 + int((gy2 - gy1) * frac)
        d.line([(gx1 + 3, yy), (gx2 - 3, yy)], fill="#151e30", width=1)

    def series(vals: List[int], color: str, width: int = 2):
        if len(vals) < 2:
            return
        pts = [
            (gx1 + 4 + int((gx2 - gx1 - 8) * idx / (len(vals) - 1)), gy2 - 4 - int((gy2 - gy1 - 8) * max(0, min(100, v)) / 100))
            for idx, v in enumerate(vals)
        ]
        d.line(pts, fill=color, width=width)

    series(stats.get("ram_history", [ram] * 10), ram_col, 1)
    series(stats.get("cpu_history", [cpu] * 10), accent, 2)
    series(stats.get("gpu_history", [gpu] * 10), gpu_col, 2)

    if not full_curves:
        # Bottom VRAM bar
        v_used = stats.get("vram_used_gb", 0.0)
        v_tot = max(1.0, stats.get("vram_total_gb", 8.0))
        vpct = min(100, int(v_used / v_tot * 100))
        d.text((6, H - 18), f"VRAM {v_used:.1f}/{v_tot:.0f}G", fill=muted, font=_font(10, bold=True))
        bx = 96
        bw = W - bx - 6
        d.rounded_rectangle([bx, H - 16, bx + bw, H - 6], radius=4, fill="#131a27")
        d.rounded_rectangle([bx, H - 16, bx + max(4, int(bw * vpct / 100)), H - 6], radius=4, fill=gpu_col)


def render_dashboard(
    theme_id: str,
    stats: Dict,
    accent: str = "#e8d5b7",
    show_clock: bool = True,
    show_cpu: bool = True,
    show_ram: bool = True,
    show_pct: bool = False,
    layer: int = 0,
) -> Image.Image:
    img = Image.new("RGB", (W, H), "#04060a")
    d = ImageDraw.Draw(img)

    cpu = int(stats["cpu_pct"])
    ram = int(stats["ram_pct"])
    gpu = int(stats.get("gpu_pct", 0))
    gtemp = int(stats.get("gpu_temp", 0))
    hm = stats["time_hm"]
    muted = "#7b879d"
    track_bg = "#131a27"
    track_border = "#243044"
    ram_accent = "#38bdf8" if accent.lower() == "#e8d5b7" else accent
    gpu_accent = "#22c55e"

    # ---------- MULTI-LAYER ADAPTIVE THEMES ----------
    if theme_id == "adaptive_studio":
        if layer == 1:
            _draw_cores_matrix(d, stats, accent, show_clock, show_pct, gaming_style=False)
            return img
        if layer == 2:
            _draw_highload_zoom(d, stats, accent, show_pct, full_curves=False)
            return img
        # Layer 0: Top-View (Clock + CPU, RAM, GPU bars!)
        if show_clock:
            d.text((6, -2), hm, fill="#f8fafc", font=_font(38, bold=True))
            if gtemp:
                d.text((W - 50, 12), f"{gtemp}°C", fill=muted, font=_font(13, bold=True))
        bars = []
        if show_cpu:
            bars.append(("CPU", cpu, _load_color(cpu, accent)))
        if show_ram:
            bars.append(("RAM", ram, _load_color(ram, ram_accent)))
        bars.append(("GPU", gpu, _load_color(gpu, gpu_accent)))
        y = 48 if show_clock else 16
        bh = 21
        f_lbl = _font(11, bold=True)
        for label, val, col in bars:
            d.text((6, y + 3), label, fill=muted, font=f_lbl)
            bx = 40
            bw = (W - bx - 6) if not show_pct else (W - bx - 38)
            d.rounded_rectangle([bx, y, bx + bw, y + bh], radius=5, fill=track_bg, outline=track_border, width=1)
            fw = max(5, int((bw - 4) * val / 100))
            d.rounded_rectangle([bx + 2, y + 2, bx + 2 + fw, y + bh - 2], radius=3, fill=col)
            if show_pct:
                d.text((bx + bw + 6, y + 3), f"{val:2d}%", fill="#e2e8f0", font=f_lbl)
            y += bh + 7
        return img

    if theme_id == "gaming_hud":
        if layer == 1:
            _draw_cores_matrix(d, stats, accent, show_clock, show_pct, gaming_style=True)
            return img
        if layer == 2:
            _draw_highload_zoom(d, stats, accent, show_pct, full_curves=True)
            return img
        # Layer 0: Compact Segmented GPU / CPU / RAM HUD
        if show_clock:
            d.text((6, 0), hm, fill="#f8fafc", font=_font(34, bold=True))
        d.text((W - 58, 10), f"GPU {gtemp}°", fill=gpu_accent, font=_font(11, bold=True))
        y = 46
        f_lbl = _font(11, bold=True)
        segs, sx, sw, gap = 16, 40, 9, 3
        for label, val, base_c in [("GPU", gpu, gpu_accent), ("CPU", cpu, accent), ("RAM", ram, ram_accent)]:
            d.text((6, y + 4), label, fill=muted, font=f_lbl)
            lit = max(1 if val > 0 else 0, round(val / 100 * segs))
            for i in range(segs):
                scol = ("#ef4444" if i >= 14 else ("#f59e0b" if i >= 11 else base_c)) if i < lit else "#151d2b"
                d.rounded_rectangle([sx + i * (sw + gap), y, sx + i * (sw + gap) + sw, y + 21], radius=2, fill=scol)
            y += 29
        return img

    # ---------- SINGLE-VIEW THEMES ----------
    if theme_id == "cpu_cores_single":
        _draw_cores_matrix(d, stats, accent, show_clock, show_pct, gaming_style=False)
        return img

    if theme_id == "studio_minimal":
        if show_clock:
            f_clk = _font(48, bold=True)
            tb = d.textbbox((0, 0), hm, font=f_clk)
            d.text(((W - (tb[2] - tb[0])) // 2, -2), hm, fill="#f8fafc", font=f_clk)
        bars = []
        if show_cpu:
            bars.append(("CPU", cpu, _load_color(cpu, accent)))
        if show_ram:
            bars.append(("RAM", ram, _load_color(ram, ram_accent)))
        y = 62 if show_clock else 24
        bh = 28 if len(bars) == 2 else 40
        f_lbl = _font(13, bold=True)
        for label, val, col in bars:
            d.text((6, y + (bh - 15) // 2), label, fill=muted, font=f_lbl)
            bx = 44
            bw = (W - bx - 6) if not show_pct else (W - bx - 40)
            d.rounded_rectangle([bx, y, bx + bw, y + bh], radius=6, fill=track_bg, outline=track_border, width=1)
            fw = max(6, int((bw - 4) * val / 100))
            d.rounded_rectangle([bx + 2, y + 2, bx + 2 + fw, y + bh - 2], radius=4, fill=col)
            if show_pct:
                d.text((bx + bw + 6, y + (bh - 15) // 2), f"{val:2d}%", fill="#e2e8f0", font=f_lbl)
            y += bh + 10

    elif theme_id == "segmented_vu":
        if show_clock:
            f_clk = _font(46, bold=True)
            tb = d.textbbox((0, 0), hm, font=f_clk)
            d.text(((W - (tb[2] - tb[0])) // 2, -2), hm, fill="#f8fafc", font=f_clk)
        bars = []
        if show_cpu:
            bars.append(("CPU", cpu))
        if show_ram:
            bars.append(("RAM", ram))
        y = 60 if show_clock else 24
        f_lbl = _font(12, bold=True)
        segs, sx, sw, gap = 16, 42, 9, 3
        for label, val in bars:
            d.text((6, y + 6), label, fill=muted, font=f_lbl)
            lit = max(1 if val > 0 else 0, round(val / 100 * segs))
            for i in range(segs):
                scol = ("#ef4444" if i >= 14 else ("#f59e0b" if i >= 11 else accent)) if i < lit else "#151d2b"
                d.rounded_rectangle([sx + i * (sw + gap), y, sx + i * (sw + gap) + sw, y + 28], radius=2, fill=scol)
            y += 37

    elif theme_id == "sparkline_pro":
        if show_clock:
            d.text((6, 0), hm, fill="#f8fafc", font=_font(34, bold=True))
        f_lbl = _font(11, bold=True)
        if show_cpu:
            d.text((104, 6), "CPU", fill=muted, font=f_lbl)
            d.rounded_rectangle([136, 8, W - 6, 18], radius=3, fill=track_bg)
            d.rounded_rectangle([136, 8, 136 + max(4, int((W - 142) * cpu / 100)), 18], radius=3, fill=_load_color(cpu, accent))
        if show_ram:
            d.text((104, 24), "RAM", fill=muted, font=f_lbl)
            d.rounded_rectangle([136, 26, W - 6, 36], radius=3, fill=track_bg)
            d.rounded_rectangle([136, 26, 136 + max(4, int((W - 142) * ram / 100)), 36], radius=3, fill=ram_accent)
        gx1, gy1, gx2, gy2 = 4, 46, W - 5, H - 4
        d.rounded_rectangle([gx1, gy1, gx2, gy2], radius=6, fill="#0b101b", outline="#1e293b", width=1)
        mid_y = (gy1 + gy2) // 2
        d.line([(gx1 + 3, mid_y), (gx2 - 3, mid_y)], fill="#1a2234", width=1)

        def draw_series(vals: List[int], color: str):
            if len(vals) < 2:
                return
            pts = [
                (gx1 + 4 + int((gx2 - gx1 - 8) * idx / (len(vals) - 1)), gy2 - 4 - int((gy2 - gy1 - 8) * max(0, min(100, v)) / 100))
                for idx, v in enumerate(vals)
            ]
            d.line(pts, fill=color, width=2)

        if show_ram:
            draw_series(stats.get("ram_history", [ram] * 10), ram_accent)
        if show_cpu:
            draw_series(stats.get("cpu_history", [cpu] * 10), accent)

    elif theme_id == "cockpit_4":
        if show_clock:
            d.text((6, 0), hm, fill="#f8fafc", font=_font(38, bold=True))
        f_up = _font(11, bold=True)
        up_txt = f"GPU {gtemp}°C" if gtemp else f"UP {stats.get('uptime_str', '')}"
        tb = d.textbbox((0, 0), up_txt, font=f_up)
        d.rounded_rectangle([W - (tb[2] - tb[0]) - 18, 12, W - 5, 32], radius=5, fill="#111827", outline="#243044", width=1)
        d.text((W - (tb[2] - tb[0]) - 11, 15), up_txt, fill=gpu_accent if gtemp else accent, font=f_up)
        y1, y2 = 52, H - 5
        d.rounded_rectangle([5, y1, 117, y2], radius=8, fill="#0d121d", outline="#1f293b", width=1)
        d.rounded_rectangle([123, y1, W - 5, y2], radius=8, fill="#0d121d", outline="#1f293b", width=1)
        d.text((13, y1 + 8), "CPU", fill=muted, font=_font(11, bold=True))
        d.text((13, y1 + 24), f"{cpu}%" if show_pct else "LOAD", fill="#f8fafc", font=_font(18, bold=True))
        d.rounded_rectangle([13, y2 - 22, 109, y2 - 9], radius=4, fill=track_bg)
        d.rounded_rectangle([13, y2 - 22, 13 + max(5, int(96 * cpu / 100)), y2 - 9], radius=4, fill=_load_color(cpu, accent))
        d.text((131, y1 + 8), "RAM", fill=muted, font=_font(11, bold=True))
        d.text((131, y1 + 24), f"{stats.get('ram_used_gb', 0):.0f}/{stats.get('ram_total_gb', 0):.0f}G", fill="#f8fafc", font=_font(18, bold=True))
        d.rounded_rectangle([131, y2 - 22, W - 13, y2 - 9], radius=4, fill=track_bg)
        d.rounded_rectangle([131, y2 - 22, 131 + max(5, int((W - 144) * ram / 100)), y2 - 9], radius=4, fill=_load_color(ram, ram_accent))

    elif theme_id == "typo_clock":
        f_huge = _font(66, bold=True)
        tb = d.textbbox((0, 0), hm, font=f_huge)
        d.text(((W - (tb[2] - tb[0])) // 2, 12), hm, fill="#f8fafc", font=f_huge)
        d.line([(24, 96), (W - 24, 96)], fill=accent, width=2)
        wd = stats.get("weekday_de", "")
        f_wd = _font(14, bold=True)
        wb = d.textbbox((0, 0), wd, font=f_wd)
        d.text(((W - (wb[2] - wb[0])) // 2, 104), wd, fill=muted, font=f_wd)

    elif theme_id == "dual_columns":
        if show_clock:
            hh, mm = hm.split(":")
            f_big = _font(54, bold=True)
            d.text((10, 2), hh, fill="#f8fafc", font=f_big)
            d.text((10, 62), mm, fill=accent, font=f_big)
            d.line([(96, 8), (96, H - 8)], fill="#1e293b", width=1)
        f_lbl = _font(11, bold=True)
        cols = []
        if show_cpu:
            cols.append(("CPU", cpu, _load_color(cpu, accent)))
        if show_ram:
            cols.append(("RAM", ram, _load_color(ram, ram_accent)))
        cx = 112 if show_clock else 66
        for label, val, col in cols:
            top, bot, cw = 12, 112, 48
            d.rounded_rectangle([cx, top, cx + cw, bot], radius=7, fill=track_bg, outline=track_border, width=1)
            fh = max(6, int((bot - top - 4) * val / 100))
            d.rounded_rectangle([cx + 2, bot - 2 - fh, cx + cw - 2, bot - 2], radius=5, fill=col)
            tb = d.textbbox((0, 0), label, font=f_lbl)
            d.text((cx + (cw - (tb[2] - tb[0])) // 2, bot + 5), label, fill=muted, font=f_lbl)
            cx += 64

    elif theme_id == "horizon_bars":
        if show_clock:
            f_clk = _font(44, bold=False)
            tb = d.textbbox((0, 0), hm, font=f_clk)
            d.text(((W - (tb[2] - tb[0])) // 2, 0), hm, fill="#f8fafc", font=f_clk)
        y = 56 if show_clock else 22
        bx, bw = 6, W - 12
        f_tiny = _font(11, bold=True)
        if show_cpu:
            d.text((bx, y), "CPU" + (f"  {cpu}%" if show_pct else ""), fill=muted, font=f_tiny)
            y += 15
            d.rounded_rectangle([bx, y, bx + bw, y + 15], radius=6, fill=track_bg)
            d.rounded_rectangle([bx, y, bx + max(6, int(bw * cpu / 100)), y + 15], radius=6, fill=_load_color(cpu, accent))
            y += 22
        if show_ram:
            d.text((bx, y), "RAM" + (f"  {ram}%" if show_pct else ""), fill=muted, font=f_tiny)
            y += 15
            d.rounded_rectangle([bx, y, bx + bw, y + 15], radius=6, fill=track_bg)
            d.rounded_rectangle([bx, y, bx + max(6, int(bw * ram / 100)), y + 15], radius=6, fill=_load_color(ram, ram_accent))
        for t in (0, 25, 50, 75, 100):
            tx = bx + int(bw * t / 100)
            d.line([(tx, H - 6), (tx, H - 2)], fill="#334155", width=1)

    elif theme_id == "pomodoro_focus":
        d.text((10, 8), "DEEP WORK", fill=accent, font=_font(12, bold=True))
        d.text((W - 36, 8), stats.get("weekday_de", "")[:2], fill=muted, font=_font(12, bold=True))
        f_clk = _font(48, bold=True)
        tb = d.textbbox((0, 0), hm, font=f_clk)
        d.text(((W - (tb[2] - tb[0])) // 2, 26), hm, fill="#f8fafc", font=f_clk)
        now_min = int(hm.split(":")[1])
        cycle_pct = ((now_min % 25) + 1) / 25.0
        bx, by, bw, bh = 10, 96, W - 20, 18
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=9, fill=track_bg, outline=track_border, width=1)
        d.rounded_rectangle([bx + 2, by + 2, bx + 2 + max(8, int((bw - 4) * cycle_pct)), by + bh - 2], radius=7, fill=accent)
        d.text((10, 118), f"SESSION {now_min % 25:02d} / 25 MIN", fill=muted, font=_font(10, bold=True))

    elif theme_id == "zen_wave":
        for layer_i, (amp, freq, phase, col) in enumerate([(14, 2.2, 0.0, "#1e293b"), (18, 1.7, 1.4, "#334155"), (12, 2.8, 2.5, accent)]):
            pts = [(x, int(96 + math.sin(x / W * math.pi * 2 * freq + phase) * amp)) for x in range(0, W, 3)]
            d.line(pts, fill=col, width=2 if layer_i == 2 else 1)
        if show_clock:
            d.text((10, 6), hm, fill="#f8fafc", font=_font(42, bold=False))
        d.text((12, 54), stats.get("weekday_de", ""), fill=muted, font=_font(11, bold=True))

    return img
