"""
240x135 scenes for the K95 silent live mode.

Layout rule (flash wear): the module erases 4 KB sectors = 2048 px ≈ 8.5 rows.
Header (rows 0..33) and footer stay constant per scene; changing values sit in the
middle band, so a value change rewrites only a few sectors instead of all 16.
"""
import datetime
import threading
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

W, H = 240, 135
BG = (11, 13, 18)
PANEL = (22, 26, 35)
MUTED = (138, 148, 166)
TEXT = (237, 241, 247)
WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WEEKDAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Display language for all scene texts ("de" or "en"); set by the live engine under RENDER_LOCK.
LANG = "de"
RENDER_LOCK = threading.RLock()


def tr(de: str, en: str) -> str:
    return en if LANG == "en" else de

_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(size: int, kind: str = "regular") -> ImageFont.FreeTypeFont:
    names = {
        "regular": ["segoeui.ttf"],
        "bold": ["segoeuib.ttf"],
        "num": ["bahnschrift.ttf", "segoeuib.ttf"],
    }[kind]
    key = (kind, size)
    if key not in _FONT_CACHE:
        f = None
        for n in names:
            try:
                f = ImageFont.truetype(n, size)
                break
            except Exception:
                continue
        _FONT_CACHE[key] = f or ImageFont.load_default()
    return _FONT_CACHE[key]


def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = (h or "#e8d5b7").lstrip("#")
    if len(h) != 6:
        return (232, 213, 183)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _canvas():
    im = Image.new("RGB", (W, H), BG)
    return im, ImageDraw.Draw(im)


def _fit(d: ImageDraw.ImageDraw, text: str, max_w: int, start: int, kind: str = "bold", min_size: int = 12):
    size = start
    while size > min_size:
        f = font(size, kind)
        if d.textlength(text, font=f) <= max_w:
            return f
        size -= 1
    f = font(min_size, kind)
    while text and d.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return f


def _ellipsize(d, text, f, max_w):
    if d.textlength(text, font=f) <= max_w:
        return text
    while text and d.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return text + "…"


def _header(d, label: str, acc, right: str = ""):
    d.rectangle([0, 0, W, 3], fill=acc)
    d.text((10, 9), label, font=font(13, "bold"), fill=acc)
    if right:
        f = font(12)
        d.text((W - 10 - d.textlength(right, font=f), 10), right, font=f, fill=MUTED)


def _footer(d, text: str):
    f = font(11)
    d.text((10, H - 18), text, font=f, fill=MUTED)


# ---------- small vector icons ----------

def icon_pad(d, x, y, c):
    d.rounded_rectangle([x, y + 4, x + 30, y + 20], radius=8, fill=c)
    d.rectangle([x + 6, y + 10, x + 12, y + 12], fill=BG)
    d.rectangle([x + 8, y + 8, x + 10, y + 14], fill=BG)
    d.ellipse([x + 20, y + 8, x + 23, y + 11], fill=BG)
    d.ellipse([x + 23, y + 12, x + 26, y + 15], fill=BG)


def icon_note(d, x, y, c):
    d.ellipse([x + 2, y + 16, x + 12, y + 24], fill=c)
    d.rectangle([x + 10, y, x + 12, y + 20], fill=c)
    d.polygon([(x + 12, y), (x + 22, y + 4), (x + 22, y + 8), (x + 12, y + 5)], fill=c)


def icon_bell(d, x, y, c):
    d.pieslice([x + 2, y, x + 22, y + 24], 180, 360, fill=c)
    d.rectangle([x + 2, y + 12, x + 22, y + 18], fill=c)
    d.rectangle([x, y + 18, x + 24, y + 20], fill=c)
    d.ellipse([x + 9, y + 20, x + 15, y + 26], fill=c)


def icon_warn(d, x, y, c):
    d.polygon([(x + 13, y), (x + 26, y + 24), (x, y + 24)], fill=c)
    d.rectangle([x + 12, y + 8, x + 14, y + 16], fill=BG)
    d.rectangle([x + 12, y + 19, x + 14, y + 21], fill=BG)


def icon_dot(d, x, y, c):
    d.ellipse([x + 4, y + 4, x + 20, y + 20], fill=c)


ICONS = {"pad": icon_pad, "note": icon_note, "bell": icon_bell, "warn": icon_warn, "dot": icon_dot}


# ---------- scenes ----------

def _bucket(v: int, step: int) -> int:
    return int(min(100, max(0, round(v / step) * step)))


def scene_monitor(stats: Dict, accent: str = "#e8d5b7", step: int = 10, stamp: Optional[str] = None) -> Image.Image:
    """Calm system monitor: values rounded to `step` %, so it only changes on real shifts."""
    acc = hex_rgb(accent)
    im, d = _canvas()
    _header(d, "SYSTEM", acc, f"{tr('Stand', 'as of')} {stamp or datetime.datetime.now().strftime('%H:%M')}")
    rows = [
        ("CPU", _bucket(stats.get("cpu_pct", 0), step), ""),
        ("GPU", _bucket(stats.get("gpu_pct", 0), step), f"{stats.get('gpu_temp', 0)}°" if stats.get("gpu_temp") else ""),
        ("RAM", _bucket(stats.get("ram_pct", 0), step), f"{stats.get('ram_used_gb', 0):.0f} GB" if stats.get("ram_used_gb") else ""),
    ]
    y = 36
    for name, val, extra in rows:
        col = (239, 68, 68) if val >= 90 else (245, 158, 11) if val >= 70 else acc
        d.text((10, y + 2), name, font=font(13, "bold"), fill=MUTED)
        d.rounded_rectangle([48, y + 6, 160, y + 16], radius=5, fill=PANEL)
        if val:
            d.rounded_rectangle([48, y + 6, 48 + int(112 * val / 100), y + 16], radius=5, fill=col)
        d.text((168, y - 2), f"{val}%", font=font(19, "num"), fill=TEXT)
        if extra:
            f = font(10)
            d.text((W - 8 - d.textlength(extra, font=f), y + 21), extra, font=f, fill=MUTED)
        y += 31
    return im


def scene_game_start(name: str, started: datetime.datetime, accent: str = "#a78bfa") -> Image.Image:
    acc = hex_rgb(accent)
    im, d = _canvas()
    _header(d, "GAME ON", acc, f"{tr('seit', 'since')} {started:%H:%M}")
    icon_pad(d, 10, 40, acc)
    f = _fit(d, name, W - 60, 24)
    d.text((50, 40), name, font=f, fill=TEXT)
    d.rounded_rectangle([10, 82, W - 10, 108], radius=8, fill=mix(BG, acc, 0.22))
    msg = tr("BITTE NICHT STÖREN", "PLEASE DO NOT DISTURB")
    fm = font(14, "bold")
    d.text(((W - d.textlength(msg, font=fm)) / 2, 86), msg, font=fm, fill=acc)
    _footer(d, tr("Bilanz folgt nach dem Spiel", "Summary after the game"))
    return im


def scene_game_summary(name: str, minutes: int, peak_gpu_temp: int, avg_gpu: int, peak_cpu: int,
                       ended: datetime.datetime, accent: str = "#a78bfa") -> Image.Image:
    acc = hex_rgb(accent)
    im, d = _canvas()
    _header(d, "GG · SESSION", acc, f"{tr('Ende', 'ended')} {ended:%H:%M}")
    f = _fit(d, name, W - 20, 18)
    d.text((10, 26), name, font=f, fill=TEXT)
    h, m = divmod(max(0, minutes), 60)
    d.text((10, 52), f"{h}h {m:02d}m" if h else f"{m} min", font=font(30, "num"), fill=acc)
    stats = [("GPU max", f"{peak_gpu_temp}°" if peak_gpu_temp else "–"), (tr("GPU Ø", "GPU avg"), f"{avg_gpu}%"), ("CPU max", f"{peak_cpu}%")]
    x = 10
    for lab, val in stats:
        d.text((x, 96), lab, font=font(10), fill=MUTED)
        d.text((x, 108), val, font=font(16, "num"), fill=TEXT)
        x += 78
    return im


def scene_break(name: str, minutes: int, accent: str = "#f59e0b") -> Image.Image:
    acc = hex_rgb(accent)
    im, d = _canvas()
    _header(d, tr("PAUSE?", "BREAK?"), acc, name[:18])
    h, m = divmod(minutes, 60)
    d.text((10, 34), f"{h}h {m:02d}m", font=font(38, "num"), fill=acc)
    d.text((10, 82), tr("gespielt – kurz aufstehen,", "played – stand up,"), font=font(14), fill=TEXT)
    d.text((10, 100), tr("trinken, Augen entspannen.", "drink, rest your eyes."), font=font(14), fill=TEXT)
    return im


STATUS_PRESETS = [
    {"id": "dnd", "label": "NICHT STÖREN", "sub": "Bitte später wiederkommen", "color": "#ef4444", "icon": "dot",
     "label_en": "DO NOT DISTURB", "sub_en": "Please come back later"},
    {"id": "meeting", "label": "IM MEETING", "sub": "Kamera & Mikro an", "color": "#f59e0b", "icon": "bell",
     "label_en": "IN A MEETING", "sub_en": "Camera & mic on"},
    {"id": "gaming", "label": "ZOCKE GERADE", "sub": "Headset auf – Nachricht schreiben", "color": "#a78bfa", "icon": "pad",
     "label_en": "GAMING", "sub_en": "Headset on – send a message"},
    {"id": "focus", "label": "FOKUS", "sub": "Deep Work läuft", "color": "#38bdf8", "icon": "dot",
     "label_en": "FOCUS", "sub_en": "Deep work in progress"},
    {"id": "brb", "label": "GLEICH ZURÜCK", "sub": "Bin kurz weg", "color": "#22c55e", "icon": "dot",
     "label_en": "BACK SOON", "sub_en": "Away for a moment"},
]


def status_presets() -> list:
    """Status presets with label/sub in the current LANG."""
    out = []
    for p in STATUS_PRESETS:
        q = {k: v for k, v in p.items() if not k.endswith("_en")}
        if LANG == "en":
            q["label"], q["sub"] = p["label_en"], p["sub_en"]
        out.append(q)
    return out


def scene_status(label: str, sub: str = "", color: str = "#ef4444", icon: str = "dot",
                 since: Optional[datetime.datetime] = None) -> Image.Image:
    acc = hex_rgb(color)
    im, d = _canvas()
    d.rectangle([0, 0, W, H], fill=mix(BG, acc, 0.10))
    d.rectangle([0, 0, 6, H], fill=acc)
    ICONS.get(icon, icon_dot)(d, 18, 22, acc)
    d.text((52, 18), "STATUS", font=font(12, "bold"), fill=acc)
    if since:
        f = font(11)
        t = f"{tr('seit', 'since')} {since:%H:%M}"
        d.text((W - 10 - d.textlength(t, font=f), 19), t, font=f, fill=MUTED)
    f = _fit(d, label, W - 32, 30)
    d.text((18, 52), label, font=f, fill=TEXT)
    if sub:
        fs = font(13)
        d.text((18, 98), _ellipsize(d, sub, fs, W - 30), font=fs, fill=MUTED)
    return im


def scene_event(title: str, text: str = "", color: str = "#38bdf8", icon: str = "bell",
                at: Optional[datetime.datetime] = None, source: str = "") -> Image.Image:
    acc = hex_rgb(color)
    im, d = _canvas()
    _header(d, (source or tr("MELDUNG", "MESSAGE")).upper()[:18], acc, f"{(at or datetime.datetime.now()):%H:%M}")
    ICONS.get(icon, icon_bell)(d, 10, 36, acc)
    ft = _fit(d, title, W - 54, 22)
    d.text((44, 36), title, font=ft, fill=TEXT)
    if text:
        fs = font(13)
        words, lines, cur = text.split(), [], ""
        for w in words:
            nxt = (cur + " " + w).strip()
            if d.textlength(nxt, font=fs) <= W - 20:
                cur = nxt
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        y = 74
        for ln in lines[:3]:
            d.text((10, y), _ellipsize(d, ln, fs, W - 20), font=fs, fill=MUTED)
            y += 18
    return im


def scene_alert(title: str, value: str, hint: str = "", at: Optional[datetime.datetime] = None) -> Image.Image:
    red = (239, 68, 68)
    im, d = _canvas()
    d.rectangle([0, 0, W, H], fill=(38, 12, 14))
    _header(d, tr("WARNUNG", "WARNING"), red, f"{(at or datetime.datetime.now()):%H:%M}")
    icon_warn(d, 10, 38, red)
    d.text((46, 34), title, font=_fit(d, title, W - 56, 20), fill=TEXT)
    d.text((46, 58), value, font=font(32, "num"), fill=red)
    if hint:
        d.text((10, 108), hint, font=font(12), fill=MUTED)
    return im


def scene_music(artist: str, title: str, accent: str = "#22c55e", at: Optional[datetime.datetime] = None) -> Image.Image:
    acc = hex_rgb(accent)
    im, d = _canvas()
    _header(d, "NOW PLAYING", acc, f"{(at or datetime.datetime.now()):%H:%M}")
    icon_note(d, 12, 40, acc)
    ft = font(20, "bold")
    words, lines, cur = title.split(), [], ""
    for w in words:
        nxt = (cur + " " + w).strip()
        if d.textlength(nxt, font=ft) <= W - 54:
            cur = nxt
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    y = 34
    for ln in lines[:2]:
        d.text((44, y), _ellipsize(d, ln, ft, W - 54), font=ft, fill=TEXT)
        y += 26
    fa = font(14)
    d.text((44, y + 6), _ellipsize(d, artist, fa, W - 54), font=fa, fill=acc)
    return im


def scene_countdown(label: str, target: datetime.datetime, now: Optional[datetime.datetime] = None,
                    accent: str = "#e8d5b7") -> Image.Image:
    """Shows the target time; the remaining time is rounded to 30 min (few updates)."""
    acc = hex_rgb(accent)
    now = now or datetime.datetime.now()
    im, d = _canvas()
    _header(d, "COUNTDOWN", acc, (f"{WEEKDAYS_EN[now.weekday()]} {now:%b %d}" if LANG == "en" else f"{WEEKDAYS[now.weekday()]} {now:%d.%m.}"))
    d.text((10, 28), _ellipsize(d, label.upper(), font(15, "bold"), W - 20), font=font(15, "bold"), fill=MUTED)
    d.text((10, 46), f"{target:%H:%M}", font=font(44, "num"), fill=TEXT)
    mins = int((target - now).total_seconds() // 60)
    if mins <= 0:
        rest = tr("jetzt!", "now!")
    else:
        r = int(round(mins / 30) * 30) or 30
        h, m = divmod(r, 60)
        rest = (f"{tr('noch', '')} ~{h} h {m:02d} min" if h else f"{tr('noch', '')} ~{m} min").strip() + tr("", " left")
    d.text((10, 104), rest, font=font(15), fill=acc)
    return im


def scene_idle(text: str = "K95 LIVE", sub: str = "", accent: str = "#e8d5b7") -> Image.Image:
    sub = sub or tr("wartet auf Ereignisse", "waiting for events")
    acc = hex_rgb(accent)
    im, d = _canvas()
    d.rectangle([0, 0, W, 3], fill=acc)
    f = font(28, "bold")
    d.text(((W - d.textlength(text, font=f)) / 2, 40), text, font=f, fill=TEXT)
    fs = font(13)
    d.text(((W - d.textlength(sub, font=fs)) / 2, 84), sub, font=fs, fill=MUTED)
    return im
