"""
K95 Display Studio — Zero-Loading Hardware-GIF & Static 240x135 Render Engine.

Design philosophy (honest hardware reality):
- Uploading custom graphics to the RedThunder K95 TFT (cmd 0x0D + 0x0C) writes to Flash
  and triggers the firmware's built-in "Loading 0%..100%" screen (~9s per frame, USB Wired only).
- Therefore, continuous 20s polling loops are bad UX.
- Instead, K95 Display Studio generates:
  1. Seamless looping Hardware-GIF animations (8 frames default, uploaded ONCE via USB,
     then played locally forever on USB, 2.4 GHz AND Bluetooth with ZERO loading screens).
  2. Crisp 1-frame static designs (~9s once-only upload).
  3. Custom PNG/JPG/GIF/WEBP converter with exact 240x135 preview before upload.
- For silent live clock updates, use cmd 0x0B (works silently on USB & 2.4 GHz in native Time mode).
"""
import base64
import io
import math
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

W, H = 240, 135

STUDIO_DESIGNS: List[Dict] = [
    # --- Animated Hardware GIFs (once-only USB upload -> loops forever on USB / 2.4GHz / BT) ---
    {
        "id": "zen_wave",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 140,
        "name_de": "Zen Horizon Wave",
        "name_en": "Zen Horizon Wave",
        "desc_de": "Ruhige, mehrschichtige Welle — einmal laden, läuft endlos auch kabellos.",
        "desc_en": "Calm multi-layer wave — upload once, loops endlessly even wirelessly.",
    },
    {
        "id": "breathing_ring",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 160,
        "name_de": "Calm Breathing Halo",
        "name_en": "Calm Breathing Halo",
        "desc_de": "Sanft atmender Fokus-Lichtring mit feiner Minimal-Skala.",
        "desc_en": "Softly breathing focus light ring with minimalist scale.",
    },
    {
        "id": "starfield_drift",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 130,
        "name_de": "Deep Space Drift",
        "name_en": "Deep Space Drift",
        "desc_de": "Dezentes, ruhiges Sternenfeld mit Parallax-Bewegung.",
        "desc_en": "Subtle calm starfield with gentle parallax drift.",
    },
    {
        "id": "ambient_bars",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 120,
        "name_de": "Studio Ambient Pulse",
        "name_en": "Studio Ambient Pulse",
        "desc_de": "Elegante, ruhige Studio-Balken mit weicher Wellenbewegung.",
        "desc_en": "Elegant calm studio bars with smooth wave motion.",
    },
    {
        "id": "radar_sweep",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 130,
        "name_de": "Minimal Radar Sweep",
        "name_en": "Minimal Radar Sweep",
        "desc_de": "Präziser dunkler Radar-Sweep mit feinen konzentrischen Ringen.",
        "desc_en": "Crisp dark radar sweep with fine concentric rings.",
    },
    {
        "id": "cyber_grid",
        "kind": "animated",
        "frames": 8,
        "delay_ms": 130,
        "name_de": "Horizon Perspective Grid",
        "name_en": "Horizon Perspective Grid",
        "desc_de": "Sanft gleitendes Perspektiv-Raster unter ruhigem Horizont.",
        "desc_en": "Gently gliding perspective grid beneath a calm horizon.",
    },
    # --- Static 1-Frame Designs (~9s once-only upload, 0% distraction) ---
    {
        "id": "clean_monogram",
        "kind": "static",
        "frames": 1,
        "delay_ms": 500,
        "name_de": "Minimal Monogram",
        "name_en": "Minimal Monogram",
        "desc_de": "Dein eigener Titel & Untertitel gestochen scharf auf tiefem Schwarz.",
        "desc_en": "Your custom title & subtitle razor-sharp on deep black.",
    },
    {
        "id": "focus_badge",
        "kind": "static",
        "frames": 1,
        "delay_ms": 500,
        "name_de": "Deep Focus Card",
        "name_en": "Deep Focus Card",
        "desc_de": "Ruhige Rahmen-Karte mit Fokus-Label und feiner Akzentlinie.",
        "desc_en": "Calm framed card with focus label and subtle accent line.",
    },
    {
        "id": "swiss_minimal",
        "kind": "static",
        "frames": 1,
        "delay_ms": 500,
        "name_de": "Swiss Grid Minimal",
        "name_en": "Swiss Grid Minimal",
        "desc_de": "Zeitloses Schweizer-Typografie-Raster mit Akzentbalken.",
        "desc_en": "Timeless Swiss typography grid with accent bar.",
    },
    {
        "id": "dark_wave_static",
        "kind": "static",
        "frames": 1,
        "delay_ms": 500,
        "name_de": "Static Horizon Art",
        "name_en": "Static Horizon Art",
        "desc_de": "Elegante statische Wellen-Grafik — maximale Ruhe am Schreibtisch.",
        "desc_en": "Elegant static wave artwork — maximum calm on your desk.",
    },
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for p in candidates:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _hex(c: str) -> Tuple[int, int, int]:
    c = (c or "#e8d5b7").lstrip("#")
    if len(c) != 6:
        return (232, 213, 183)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _mix(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def frames_to_gif_data_url(frames: List[Image.Image], delay_ms: int = 140) -> str:
    buf = io.BytesIO()
    if len(frames) == 1:
        frames[0].save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    pal_frames = [f.convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
    pal_frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=pal_frames[1:],
        duration=max(40, int(delay_ms)),
        loop=0,
        optimize=False,
    )
    return "data:image/gif;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def fit_image_to_screen(im: Image.Image, mode: str = "cover") -> Image.Image:
    im = im.convert("RGB")
    iw, ih = im.size
    if mode == "contain":
        scale = min(W / iw, H / ih)
        nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
        res = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (W, H), (0, 0, 0))
        canvas.paste(res, ((W - nw) // 2, (H - nh) // 2))
        return canvas
    # default: cover (full bleed)
    scale = max(W / iw, H / ih)
    nw, nh = max(W, int(iw * scale)), max(H, int(ih * scale))
    res = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - W) // 2
    top = (nh - H) // 2
    return res.crop((left, top, left + W, top + H))


# ---------- Frame Renderers ----------

def _render_zen_wave(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (6, 8, 12))
    d = ImageDraw.Draw(img)
    bg = (6, 8, 12)

    # 3 layered calm sine waves
    layers = [
        (0.28, 78, 16, 1.0, 0.0),
        (0.55, 88, 13, 1.5, 1.7),
        (1.00, 96, 10, 2.0, 3.1),
    ]
    for alpha, base_y, amp, freq, off in layers:
        col = _mix(bg, acc, alpha)
        fill_col = _mix(bg, acc, alpha * 0.22)
        pts = []
        for x in range(0, W + 4, 4):
            y = base_y + math.sin((x / W) * 2 * math.pi * freq + phase + off) * amp
            pts.append((x, y))
        poly = pts + [(W, H), (0, H)]
        d.polygon(poly, fill=fill_col)
        d.line(pts, fill=col, width=2)

    if title:
        d.text((14, 14), title[:18], fill=(242, 244, 248), font=_font(20, True))
    if subtitle:
        d.text((14, 40), subtitle[:28], fill=_mix(bg, acc, 0.78), font=_font(11, False))
    return img


def _render_breathing_ring(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (6, 8, 12))
    d = ImageDraw.Draw(img)
    bg = (6, 8, 12)
    cx, cy = W // 2, H // 2
    pulse = 0.5 + 0.5 * math.sin(phase)  # 0..1 smooth breath

    # Subtle outer halo rings
    for i in range(4, 0, -1):
        r = int(28 + pulse * 14 + i * 7)
        c = _mix(bg, acc, 0.12 * (5 - i) * (0.6 + 0.4 * pulse))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=2)

    # Main crisp ring
    r_main = int(28 + pulse * 14)
    d.ellipse([cx - r_main, cy - r_main, cx + r_main, cy + r_main], outline=acc, width=3)

    # Minimal ticks
    for deg in range(0, 360, 30):
        rad = math.radians(deg)
        r1 = 54
        r2 = 59 if deg % 90 == 0 else 57
        d.line(
            [(cx + r1 * math.cos(rad), cy + r1 * math.sin(rad)),
             (cx + r2 * math.cos(rad), cy + r2 * math.sin(rad))],
            fill=_mix(bg, acc, 0.45),
            width=1,
        )

    if title:
        f = _font(14, True)
        tw = d.textlength(title[:12], font=f)
        d.text((cx - tw / 2, cy - 9), title[:12], fill=(245, 247, 250), font=f)
    if subtitle:
        f2 = _font(10, False)
        sw = d.textlength(subtitle[:26], font=f2)
        d.text((cx - sw / 2, H - 18), subtitle[:26], fill=_mix(bg, acc, 0.65), font=f2)
    return img


def _render_starfield(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (5, 7, 11))
    d = ImageDraw.Draw(img)
    bg = (5, 7, 11)
    t = phase / (2 * math.pi)  # 0..1 seamless wrap

    # Deterministic stars with 3 parallax speeds
    for i in range(42):
        speed = 1 if i % 3 == 0 else (2 if i % 3 == 1 else 3)
        x0 = (i * 53 + 17) % W
        y = (i * 37 + 11) % H
        x = (x0 + t * W * speed) % W
        bright = 0.35 + 0.2 * speed
        col = _mix(bg, acc if i % 4 == 0 else (235, 240, 250), bright)
        sz = 1 if speed == 1 else (2 if speed == 2 else 2)
        d.ellipse([x, y, x + sz, y + sz], fill=col)
        if speed == 3:
            d.line([(x - 6, y + 1), (x, y + 1)], fill=_mix(bg, col, 0.45), width=1)

    if title:
        f = _font(22, True)
        tw = d.textlength(title[:16], font=f)
        d.text(((W - tw) / 2, 46), title[:16], fill=(245, 247, 250), font=f)
    if subtitle:
        f2 = _font(11, False)
        sw = d.textlength(subtitle[:28], font=f2)
        d.text(((W - sw) / 2, 76), subtitle[:28], fill=_mix(bg, acc, 0.8), font=f2)
    return img


def _render_ambient_bars(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (7, 9, 13))
    d = ImageDraw.Draw(img)
    bg = (7, 9, 13)
    n_bars = 16
    margin = 14
    gap = 4
    bw = (W - 2 * margin - (n_bars - 1) * gap) // n_bars

    for i in range(n_bars):
        v = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(phase + i * 0.55))
        bh = int(16 + v * 68)
        x1 = margin + i * (bw + gap)
        x2 = x1 + bw
        y2 = H - 14
        y1 = y2 - bh
        col = _mix(_mix(bg, acc, 0.35), acc, v)
        d.rounded_rectangle([x1, y1, x2, y2], radius=3, fill=col)
        # subtle top highlight
        d.rectangle([x1, y1, x2, min(y2, y1 + 3)], fill=(255, 252, 245))

    if title:
        d.text((14, 10), title[:18], fill=(240, 243, 248), font=_font(16, True))
    if subtitle:
        f2 = _font(10, False)
        sw = d.textlength(subtitle[:20], font=f2)
        d.text((W - 14 - sw, 14), subtitle[:20], fill=_mix(bg, acc, 0.75), font=f2)
    return img


def _render_radar_sweep(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (5, 8, 11))
    d = ImageDraw.Draw(img)
    bg = (5, 8, 11)
    cx, cy = 72, H // 2

    for r in (18, 36, 54):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=_mix(bg, acc, 0.28), width=1)
    d.line([(cx - 56, cy), (cx + 56, cy)], fill=_mix(bg, acc, 0.18), width=1)
    d.line([(cx, cy - 56), (cx, cy + 56)], fill=_mix(bg, acc, 0.18), width=1)

    # Trailing sweep wedge
    for k in range(10):
        ang = phase - k * 0.09
        col = _mix(bg, acc, max(0.05, 0.9 - k * 0.085))
        d.line([(cx, cy), (cx + 54 * math.cos(ang), cy + 54 * math.sin(ang))], fill=col, width=2 if k == 0 else 1)

    d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=acc)

    # Right side info text
    d.text((142, 34), (title or "K95")[:10], fill=(242, 245, 250), font=_font(18, True))
    d.line([(142, 60), (224, 60)], fill=_mix(bg, acc, 0.6), width=2)
    d.text((142, 68), (subtitle or "ACTIVE")[:14], fill=_mix(bg, acc, 0.85), font=_font(11, False))
    d.text((142, 86), "ZERO LOAD", fill=(130, 140, 155), font=_font(10, False))
    return img


def _render_cyber_grid(phase: float, acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (6, 7, 12))
    d = ImageDraw.Draw(img)
    bg = (6, 7, 12)
    horizon = 66
    t = phase / (2 * math.pi)  # 0..1

    # Horizon glow line
    d.line([(0, horizon), (W, horizon)], fill=acc, width=2)
    # Perspective vertical lines
    cx = W / 2
    for i in range(-6, 7):
        x_top = cx + i * 16
        x_bot = cx + i * 56
        d.line([(x_top, horizon), (x_bot, H)], fill=_mix(bg, acc, 0.35), width=1)

    # Moving horizontal perspective lines
    for i in range(6):
        frac = ((i + t) / 6.0) ** 1.8
        y = horizon + int(frac * (H - horizon))
        col = _mix(bg, acc, 0.25 + 0.65 * frac)
        d.line([(0, y), (W, y)], fill=col, width=1)

    # Title above horizon
    if title:
        f = _font(22, True)
        tw = d.textlength(title[:16], font=f)
        d.text(((W - tw) / 2, 14), title[:16], fill=(245, 247, 252), font=f)
    if subtitle:
        f2 = _font(11, False)
        sw = d.textlength(subtitle[:28], font=f2)
        d.text(((W - sw) / 2, 42), subtitle[:28], fill=_mix(bg, acc, 0.85), font=f2)
    return img


def _render_clean_monogram(acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (6, 8, 12))
    d = ImageDraw.Draw(img)
    bg = (6, 8, 12)
    d.rectangle([10, 10, W - 10, H - 10], outline=_mix(bg, acc, 0.32), width=1)
    d.rectangle([10, 10, 14, H - 10], fill=acc)

    t_str = (title or "K95 STUDIO")[:16]
    s_str = (subtitle or "CALM WORKSPACE")[:26]
    d.text((28, 36), t_str, fill=(246, 248, 252), font=_font(24, True))
    d.line([(28, 72), (160, 72)], fill=_mix(bg, acc, 0.6), width=2)
    d.text((28, 82), s_str, fill=_mix(bg, acc, 0.88), font=_font(12, False))
    return img


def _render_focus_badge(acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (8, 10, 14))
    d = ImageDraw.Draw(img)
    bg = (8, 10, 14)
    d.rounded_rectangle([12, 12, W - 12, H - 12], radius=12, fill=(14, 17, 24), outline=_mix(bg, acc, 0.55), width=2)
    d.ellipse([24, 24, 34, 34], fill=acc)
    d.text((42, 21), "FOCUS MODE", fill=_mix(bg, acc, 0.85), font=_font(11, True))

    t_str = (title or "DEEP WORK")[:16]
    s_str = (subtitle or "NO DISTRACTIONS")[:26]
    d.text((24, 50), t_str, fill=(248, 250, 252), font=_font(26, True))
    d.text((24, 92), s_str, fill=(160, 170, 185), font=_font(12, False))
    return img


def _render_swiss_minimal(acc: Tuple[int, int, int], title: str, subtitle: str) -> Image.Image:
    img = Image.new("RGB", (W, H), (10, 11, 14))
    d = ImageDraw.Draw(img)
    bg = (10, 11, 14)
    d.rectangle([0, 0, W, 8], fill=acc)
    d.line([(0, 86), (W, 86)], fill=_mix(bg, acc, 0.35), width=1)
    d.line([(160, 86), (160, H)], fill=_mix(bg, acc, 0.35), width=1)

    t_str = (title or "K95")[:14]
    s_str = (subtitle or "MECHANICAL STUDIO")[:22]
    d.text((14, 24), t_str, fill=(248, 250, 252), font=_font(34, True))
    d.text((14, 98), s_str, fill=_mix(bg, acc, 0.85), font=_font(12, False))
    d.text((172, 98), "240×135", fill=(120, 130, 145), font=_font(11, True))
    return img


def render_studio_frames(
    design_id: str,
    accent: str = "#e8d5b7",
    title: str = "K95 STUDIO",
    subtitle: str = "CALM WORKSPACE",
    frames_count: int = 8,
) -> Tuple[List[Image.Image], int]:
    """Render 1..16 frames for any studio design."""
    acc = _hex(accent)
    meta = next((d for d in STUDIO_DESIGNS if d["id"] == design_id), STUDIO_DESIGNS[0])
    delay_ms = meta["delay_ms"]

    if meta["kind"] == "static":
        if design_id == "focus_badge":
            return [_render_focus_badge(acc, title, subtitle)], delay_ms
        if design_id == "swiss_minimal":
            return [_render_swiss_minimal(acc, title, subtitle)], delay_ms
        if design_id == "dark_wave_static":
            return [_render_zen_wave(0.9, acc, title, subtitle)], delay_ms
        return [_render_clean_monogram(acc, title, subtitle)], delay_ms

    n = max(4, min(16, int(frames_count or meta["frames"])))
    out: List[Image.Image] = []
    for i in range(n):
        phase = (i / n) * 2.0 * math.pi
        if design_id == "breathing_ring":
            im = _render_breathing_ring(phase, acc, title, subtitle)
        elif design_id == "starfield_drift":
            im = _render_starfield(phase, acc, title, subtitle)
        elif design_id == "ambient_bars":
            im = _render_ambient_bars(phase, acc, title, subtitle)
        elif design_id == "radar_sweep":
            im = _render_radar_sweep(phase, acc, title, subtitle)
        elif design_id == "cyber_grid":
            im = _render_cyber_grid(phase, acc, title, subtitle)
        else:
            im = _render_zen_wave(phase, acc, title, subtitle)
        out.append(im)
    return out, delay_ms
