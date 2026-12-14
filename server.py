"""
K95 Studio — Clean FastAPI Backend built 100% on verified k95_core.py + display_studio.py.
Supports BOTH 2.4 GHz Wireless (PID 0x0150) and USB Wired (PID 0x019D).

Display architecture (zero-loading philosophy):
- No continuous 20s flash-upload loop (avoids firmware "Loading 0%" screen).
- One-time USB upload for seamless Hardware-GIF animations (4..16 frames) & static designs
  that then play locally forever on USB, 2.4 GHz AND Bluetooth.
- Silent clock sync (cmd 0x0B) over BOTH USB Wired & 2.4 GHz with zero loading screen.
"""
import base64
import datetime
import io
import json
import os
import threading
from typing import Dict, List, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageSequence
from pydantic import BaseModel

from display_studio import (
    STUDIO_DESIGNS,
    fit_image_to_screen,
    frames_to_gif_data_url,
    render_studio_frames,
)
from display_themes import SystemTelemetry, THEMES as TELEMETRY_THEMES, render_dashboard
from k95_core import HW_LED_MODES, K95Core, LIGHT_HW, MAX_SCREEN_FRAMES
from live_engine import LiveEngine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
PROFILES_DIR = os.path.join(BASE_DIR, "profiles")
BACKUPS_DIR = os.path.join(BASE_DIR, "backups")
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(PROFILES_DIR, exist_ok=True)
os.makedirs(BACKUPS_DIR, exist_ok=True)

app = FastAPI(title="K95 Studio")
core = K95Core()
telemetry = SystemTelemetry(history_len=28)
upload_state = {"uploading": False, "last_design": "", "last_time": "", "last_clock_sync": ""}


def _png_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class OptionalTelemetryAutoPush:
    """Optional background snapshot pusher for System-Monitor themes (OFF by default)."""
    def __init__(self):
        self.enabled = False
        self.theme_id = "studio_minimal"
        self.layer = 0
        self.interval_sec = 60
        self.accent = "#e8d5b7"
        self.show_pct = True
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def configure(self, enabled: bool, theme_id: str, layer: int, interval_sec: int, accent: str, show_pct: bool):
        self.theme_id = theme_id
        self.layer = layer
        self.interval_sec = max(30, min(600, int(interval_sec)))
        self.accent = accent
        self.show_pct = show_pct
        if enabled and not self.enabled:
            self.enabled = True
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        elif not enabled and self.enabled:
            self.enabled = False
            self._stop.set()

    def _loop(self):
        while not self._stop.is_set():
            try:
                if not upload_state["uploading"]:
                    upload_state["uploading"] = True
                    try:
                        st = telemetry.sample()
                        im = render_dashboard(
                            self.theme_id, st,
                            accent=self.accent, show_clock=True, show_cpu=True, show_ram=True,
                            show_pct=self.show_pct, layer=self.layer,
                        )
                        core.upload_display_images([im], delay_ms=500, gif_idx=0)
                        upload_state["last_design"] = self.theme_id
                        upload_state["last_time"] = datetime.datetime.now().strftime("%H:%M:%S")
                    finally:
                        upload_state["uploading"] = False
            except Exception:
                pass
            self._stop.wait(self.interval_sec)


telemetry_auto = OptionalTelemetryAutoPush()
live = LiveEngine(core, telemetry, upload_state)

CALM_PRESETS = [
    {
        "id": "warm_white_all",
        "name": "Warmweiß (Komplett)",
        "desc": "Ruhiges, augenfreundliches Warmweiß auf allen Tasten",
        "brightness": 4,
        "zones": {"main": "#ffe8c3", "frow": "#ffe8c3", "arrows": "#ffe8c3", "numpad": "#ffe8c3"},
    },
    {
        "id": "neutral_white_all",
        "name": "Neutralweiß Hell",
        "desc": "Klares, helles Arbeitslicht im Dunkeln",
        "brightness": 4,
        "zones": {"main": "#fffaf5", "frow": "#fffaf5", "arrows": "#fffaf5", "numpad": "#fffaf5"},
    },
    {
        "id": "focus_main_only",
        "name": "Fokus Hauptfeld",
        "desc": "Nur Buchstaben & Zahlen in Warmweiß – Randzonen aus",
        "brightness": 4,
        "zones": {"main": "#fff0d7", "frow": "#000000", "arrows": "#000000", "numpad": "#000000"},
    },
    {
        "id": "focus_main_dim_edges",
        "name": "Fokus + Sanfter Rand",
        "desc": "Hauptfeld hell Warmweiß, F-Reihe / Pfeile / Numpad sanft gedimmt",
        "brightness": 4,
        "zones": {"main": "#fff0d7", "frow": "#423a30", "arrows": "#423a30", "numpad": "#423a30"},
    },
    {
        "id": "night_dim",
        "name": "Nachtmodus Gedimmt",
        "desc": "Sehr sanftes, warmes Licht ohne Blenden",
        "brightness": 2,
        "zones": {"main": "#ffd8a8", "frow": "#7a6650", "arrows": "#7a6650", "numpad": "#7a6650"},
    },
    {
        "id": "all_off",
        "name": "Beleuchtung Aus",
        "desc": "Alle Tasten-LEDs ausschalten (maximaler Akku)",
        "brightness": 0,
        "zones": {"main": "#000000", "frow": "#000000", "arrows": "#000000", "numpad": "#000000"},
    },
]

DE_LABELS = {
    "K1": "ESC", "K2": "F1", "K3": "F2", "K4": "F3", "K5": "F4",
    "K6": "F5", "K7": "F6", "K8": "F7", "K9": "F8", "K10": "F9",
    "K11": "F10", "K12": "F11", "K13": "F12", "K94": "ENTF",
    "K14": "^", "K15": "1", "K16": "2", "K17": "3", "K18": "4",
    "K19": "5", "K20": "6", "K21": "7", "K22": "8", "K23": "9",
    "K24": "0", "K25": "ß", "K26": "´", "K27": "⌫",
    "K28": "NUM", "K29": "/", "K30": "*", "K31": "-",
    "K32": "TAB", "K33": "Q", "K34": "W", "K35": "E", "K36": "R",
    "K37": "T", "K38": "Z", "K39": "U", "K40": "I", "K41": "O",
    "K42": "P", "K43": "Ü", "K44": "+", "K62": "↵",
    "K46": "7", "K47": "8", "K48": "9", "K49": "+",
    "K50": "CAPS", "K51": "A", "K52": "S", "K53": "D", "K54": "F",
    "K55": "G", "K56": "H", "K57": "J", "K58": "K", "K59": "L",
    "K60": "Ö", "K61": "Ä", "K45": "#",
    "K63": "4", "K64": "5", "K65": "6",
    "K66": "⇧", "K96": "<", "K67": "Y", "K68": "X", "K69": "C",
    "K70": "V", "K71": "B", "K72": "N", "K73": "M", "K74": ",",
    "K75": ".", "K76": "-", "K77": "⇧", "K78": "↑",
    "K79": "1", "K80": "2", "K81": "3", "K93": "↵",
    "K82": "STRG", "K83": "WIN", "K84": "ALT", "K85": "SPACE",
    "K95": "ALT GR", "K86": "FN", "K87": "STRG",
    "K88": "←", "K89": "↓", "K90": "→", "K91": "0", "K92": ",",
}


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) != 6:
        return (0, 0, 0)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def ensure_connected(prefer: str = "auto"):
    if core.transport is None:
        core.connect(prefer=prefer)


def _extract_upload_frames(raw: bytes, fit_mode: str = "cover", max_frames: int = 12) -> List[Image.Image]:
    im = Image.open(io.BytesIO(raw))
    limit = max(1, min(MAX_SCREEN_FRAMES, int(max_frames)))
    if getattr(im, "is_animated", False):
        all_f = [fit_image_to_screen(f.copy(), mode=fit_mode) for f in ImageSequence.Iterator(im)]
        if len(all_f) > limit:
            step = len(all_f) / limit
            return [all_f[int(i * step)] for i in range(limit)]
        return all_f
    return [fit_image_to_screen(im, mode=fit_mode)]


# ---------- Pydantic Models ----------

class ConnectReq(BaseModel):
    prefer: str = "auto"


class ZonesReq(BaseModel):
    zones: Dict[str, str]
    brightness: int = 4


class HwModeReq(BaseModel):
    mode_index: int
    brightness: int = 4
    speed: int = 2
    color_slot: int = 6


class DeviceSettingsReq(BaseModel):
    sleep_val: Optional[int] = None
    debounce_val: Optional[int] = None


class ProfileSaveReq(BaseModel):
    name: str
    brightness: int = 4
    zones: Dict[str, str]


class StudioPreviewReq(BaseModel):
    accent: str = "#e8d5b7"
    title: str = "K95 STUDIO"
    subtitle: str = "CALM WORKSPACE"
    frames_count: int = 8


class StudioUploadReq(BaseModel):
    design_id: str = "zen_wave"
    accent: str = "#e8d5b7"
    title: str = "K95 STUDIO"
    subtitle: str = "CALM WORKSPACE"
    frames_count: int = 8
    delay_ms: Optional[int] = None


class TelemetryPreviewReq(BaseModel):
    accent: str = "#e8d5b7"
    show_pct: bool = True


class TelemetryPushReq(BaseModel):
    theme_id: str = "studio_minimal"
    layer: int = 0
    accent: str = "#e8d5b7"
    show_pct: bool = True


class TelemetryAutoReq(BaseModel):
    enabled: bool = False
    theme_id: str = "studio_minimal"
    layer: int = 0
    interval_sec: int = 60
    accent: str = "#e8d5b7"
    show_pct: bool = True


# ---------- Routes ----------

@app.get("/")
def root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/api/init")
def api_init():
    keys_de = [{**k, "label": DE_LABELS.get(k["id"], k["label"])} for k in core.keys]
    return {
        "keys": keys_de,
        "calm_presets": CALM_PRESETS,
        "hw_modes": HW_LED_MODES,
        "studio_designs": STUDIO_DESIGNS,
    }


@app.get("/api/status")
def api_status(prefer: str = "auto"):
    stats = telemetry.sample()
    try:
        if core.transport is None:
            core.connect(prefer=prefer)
        cfg = core.read_led_cfg()
        is_custom = bool(cfg[9])
        hw_mode = cfg[10]
        mode_idx = 18 if (is_custom or hw_mode in (19, 21)) else next((m["index"] for m in HW_LED_MODES if m["hw"] == hw_mode), 0)
        slot = 0x3A + mode_idx * 2
        b_lvl = min(range(len(LIGHT_HW)), key=lambda i: abs(LIGHT_HW[i] - cfg[slot]))
        return {
            "connected": True,
            "transport": core.transport,
            "fw_version": f"0x{core.fw_version:04X}",
            "is_custom": is_custom,
            "hw_mode": hw_mode,
            "mode_index": mode_idx,
            "brightness": b_lvl,
            "sleep_val": cfg[0x16],
            "debounce_val": cfg[0x18],
            "can_upload_display": core.transport == "wired",
            "can_sync_clock": core.transport in ("wired", "wireless"),
            "backups": sorted(os.listdir(BACKUPS_DIR)),
            "upload_state": upload_state,
            "telemetry": stats,
            "telemetry_auto": {"enabled": telemetry_auto.enabled, "interval_sec": telemetry_auto.interval_sec, "theme_id": telemetry_auto.theme_id},
        }
    except Exception as e:
        core.close()
        return {
            "connected": False,
            "transport": None,
            "error": str(e),
            "can_upload_display": False,
            "can_sync_clock": False,
            "upload_state": upload_state,
            "telemetry": stats,
            "telemetry_auto": {"enabled": telemetry_auto.enabled, "interval_sec": telemetry_auto.interval_sec, "theme_id": telemetry_auto.theme_id},
        }


@app.post("/api/connect")
def api_connect(req: ConnectReq):
    try:
        t = core.connect(prefer=req.prefer)
        return {"ok": True, "transport": t, "fw_version": f"0x{core.fw_version:04X}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/lighting/zones")
def api_lighting_zones(req: ZonesReq):
    try:
        ensure_connected()
        zmap = {z: hex_to_rgb(c) for z, c in req.zones.items()}
        core.set_custom_zones(zmap, brightness_level=req.brightness)
        return {"ok": True, "transport": core.transport}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/lighting/hw-mode")
def api_lighting_hw_mode(req: HwModeReq):
    try:
        ensure_connected()
        if not (0 <= req.mode_index < len(HW_LED_MODES)):
            raise ValueError("Ungültiger Modus")
        m = HW_LED_MODES[req.mode_index]
        cfg = core.read_led_cfg()
        cfg[9] = 1 if m.get("is_custom") else 0
        cfg[10] = m["hw"]
        cfg[0x38] = 0xFF
        cfg[0x39] = 0xFF
        slot = 0x3A + req.mode_index * 2
        cfg[slot] = LIGHT_HW[max(0, min(4, req.brightness))]
        cfg[slot + 1] = ((max(0, min(4, req.speed)) & 0x0F) << 4) | (max(0, min(7, req.color_slot)) & 0x0F)
        core.write_led_cfg(bytes(cfg))
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- Display Studio (Zero-Loading Hardware GIFs, Static Designs & Silent 0x0B Clock) ----------

@app.post("/api/display/studio-previews")
def api_display_studio_previews(req: StudioPreviewReq):
    """Render live animated GIF / PNG previews for all 10 Studio designs."""
    items = []
    for meta in STUDIO_DESIGNS:
        frames, delay_ms = render_studio_frames(
            meta["id"],
            accent=req.accent,
            title=req.title,
            subtitle=req.subtitle,
            frames_count=req.frames_count,
        )
        items.append({
            **meta,
            "actual_frames": len(frames),
            "est_upload_sec": len(frames) * 9,
            "preview": frames_to_gif_data_url(frames, delay_ms=delay_ms),
        })
    return {"designs": items}


@app.post("/api/display/upload-studio")
def api_display_upload_studio(req: StudioUploadReq):
    if upload_state["uploading"]:
        raise HTTPException(status_code=409, detail="Ein Display-Upload läuft bereits.")
    upload_state["uploading"] = True
    try:
        frames, default_delay = render_studio_frames(
            req.design_id,
            accent=req.accent,
            title=req.title,
            subtitle=req.subtitle,
            frames_count=req.frames_count,
        )
        delay_ms = req.delay_ms if req.delay_ms is not None else default_delay
        core.upload_display_images(frames, delay_ms=delay_ms, gif_idx=0)
        upload_state["last_design"] = req.design_id
        upload_state["last_time"] = datetime.datetime.now().strftime("%H:%M:%S")
        return {"ok": True, "frames": len(frames), "delay_ms": delay_ms}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        upload_state["uploading"] = False


@app.post("/api/display/preview-file")
async def api_display_preview_file(
    file: UploadFile = File(...),
    fit_mode: str = Form("cover"),
    max_frames: int = Form(10),
    delay_ms: int = Form(120),
):
    try:
        raw = await file.read()
        frames = _extract_upload_frames(raw, fit_mode=fit_mode, max_frames=max_frames)
        return {
            "ok": True,
            "frames": len(frames),
            "est_upload_sec": len(frames) * 9,
            "preview": frames_to_gif_data_url(frames, delay_ms=delay_ms),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/display/upload-file")
async def api_display_upload_file(
    file: UploadFile = File(...),
    fit_mode: str = Form("cover"),
    max_frames: int = Form(10),
    delay_ms: int = Form(120),
):
    if upload_state["uploading"]:
        raise HTTPException(status_code=409, detail="Ein Display-Upload läuft bereits.")
    upload_state["uploading"] = True
    try:
        ensure_connected(prefer="wired")
        raw = await file.read()
        frames = _extract_upload_frames(raw, fit_mode=fit_mode, max_frames=max_frames)
        core.upload_display_images(frames, delay_ms=delay_ms, gif_idx=0)
        upload_state["last_design"] = file.filename or "custom"
        upload_state["last_time"] = datetime.datetime.now().strftime("%H:%M:%S")
        return {"ok": True, "frames": len(frames)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        upload_state["uploading"] = False


@app.post("/api/display/sync-time")
def api_display_sync_time():
    """Silent clock sync (cmd 0x0B) — works on BOTH USB Wired and 2.4 GHz without Loading screen!"""
    try:
        ensure_connected()
        st = telemetry.sample()
        core.sync_screen_time_stats(cpu_pct=st["cpu_pct"], ram_pct=st["ram_pct"], vol_pct=50)
        upload_state["last_clock_sync"] = datetime.datetime.now().strftime("%H:%M:%S")
        return {"ok": True, "transport": core.transport, "synced_at": upload_state["last_clock_sync"]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/display/telemetry-previews")
def api_display_telemetry_previews(req: TelemetryPreviewReq):
    """Render live CPU / 16-Core / GPU / RAM 240x135 System-Monitor cards."""
    stats = telemetry.sample()
    items = []
    for t in TELEMETRY_THEMES:
        # Pick the most expressive layer (e.g. High-Load GPU/CPU layer for gaming_hud)
        default_lyr = 2 if t["id"] == "gaming_hud" else 0
        im = render_dashboard(
            t["id"], stats,
            accent=req.accent, show_clock=True, show_cpu=True, show_ram=True,
            show_pct=req.show_pct, layer=default_lyr,
        )
        items.append({
            "id": t["id"],
            "kind": "telemetry",
            "layer": default_lyr,
            "name_de": t["name"],
            "name_en": t["name"],
            "desc_de": t["desc"],
            "desc_en": t["desc"],
            "actual_frames": 1,
            "est_upload_sec": 9,
            "preview": _png_data_url(im),
        })
    return {"stats": stats, "designs": items}


@app.post("/api/display/push-telemetry")
def api_display_push_telemetry(req: TelemetryPushReq):
    if upload_state["uploading"]:
        raise HTTPException(status_code=409, detail="Ein Display-Upload läuft bereits.")
    upload_state["uploading"] = True
    try:
        stats = telemetry.sample()
        im = render_dashboard(
            req.theme_id, stats,
            accent=req.accent, show_clock=True, show_cpu=True, show_ram=True,
            show_pct=req.show_pct, layer=req.layer,
        )
        core.upload_display_images([im], delay_ms=500, gif_idx=0)
        upload_state["last_design"] = req.theme_id
        upload_state["last_time"] = datetime.datetime.now().strftime("%H:%M:%S")
        return {"ok": True, "stats": stats, "preview": _png_data_url(im)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        upload_state["uploading"] = False


@app.post("/api/display/telemetry-auto")
def api_display_telemetry_auto(req: TelemetryAutoReq):
    telemetry_auto.configure(
        enabled=req.enabled,
        theme_id=req.theme_id,
        layer=req.layer,
        interval_sec=req.interval_sec,
        accent=req.accent,
        show_pct=req.show_pct,
    )
    return {"ok": True, "enabled": telemetry_auto.enabled, "interval_sec": telemetry_auto.interval_sec}


# ---------- Device & Profiles ----------

@app.post("/api/device/settings")
def api_device_settings(req: DeviceSettingsReq):
    try:
        ensure_connected()
        core.set_sleep_debounce(sleep_val=req.sleep_val, debounce_val=req.debounce_val)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/device/backup")
def api_device_backup():
    try:
        ensure_connected()
        fname = f"k95_{core.transport}_manual_backup.json"
        core.backup(os.path.join(BACKUPS_DIR, fname))
        return {"ok": True, "file": fname}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/device/restore/{filename}")
def api_device_restore(filename: str):
    safe = os.path.basename(filename)
    path = os.path.join(BACKUPS_DIR, safe)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Backup-Datei nicht gefunden")
    try:
        ensure_connected()
        core.restore(path)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/profiles")
def api_profiles_list():
    items = []
    for fn in sorted(os.listdir(PROFILES_DIR)):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(PROFILES_DIR, fn), "r", encoding="utf-8") as f:
                    d = json.load(f)
                items.append({"id": fn[:-5], **d})
            except Exception:
                pass
    return {"profiles": items}


@app.post("/api/profiles")
def api_profiles_save(req: ProfileSaveReq):
    sid = "".join(c if c.isalnum() or c in "-_" else "_" for c in req.name.strip()) or "profil"
    with open(os.path.join(PROFILES_DIR, f"{sid}.json"), "w", encoding="utf-8") as f:
        json.dump({"name": req.name.strip(), "brightness": req.brightness, "zones": req.zones}, f, indent=2)
    return {"ok": True, "id": sid}


@app.delete("/api/profiles/{profile_id}")
def api_profiles_delete(profile_id: str):
    sid = "".join(c if c.isalnum() or c in "-_" else "_" for c in profile_id)
    p = os.path.join(PROFILES_DIR, f"{sid}.json")
    if os.path.exists(p):
        os.remove(p)
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- Silent Live Mode (event-driven, flash-budgeted) ----------

class LiveEnableReq(BaseModel):
    enabled: bool


class LiveStatusReq(BaseModel):
    preset: Optional[str] = None
    label: str = ""
    sub: str = ""
    color: str = ""
    icon: str = "dot"


class LiveEventReq(BaseModel):
    title: str
    text: str = ""
    color: str = "#38bdf8"
    icon: str = "bell"
    ttl_min: Optional[float] = None
    priority: str = "normal"
    source: str = ""
    token: str = ""


def _check_token(token: str):
    need = live.settings.get("api_token") or ""
    if need and token != need:
        raise HTTPException(status_code=401, detail="Falscher oder fehlender Token.")


@app.get("/api/live/state")
def api_live_state():
    return live.snapshot()


@app.post("/api/live/enable")
def api_live_enable(req: LiveEnableReq):
    if req.enabled and telemetry_auto.enabled:
        telemetry_auto.configure(False, telemetry_auto.theme_id, telemetry_auto.layer, telemetry_auto.interval_sec,
                                 telemetry_auto.accent, telemetry_auto.show_pct)
    live.set_enabled(req.enabled)
    return live.snapshot()


@app.post("/api/live/settings")
def api_live_settings(patch: Dict):
    live.update_settings(dict(patch))
    return live.snapshot()


@app.get("/api/live/previews")
def api_live_previews(lang: str = ""):
    return {"scenes": [{"id": i, "name": n, "desc": d, "preview": _png_data_url(im)} for i, n, d, im in live.previews(lang or None)]}


@app.post("/api/live/status")
def api_live_status(req: LiveStatusReq):
    live.set_status(req.preset, req.label, req.sub, req.color, req.icon)
    return live.snapshot()


@app.post("/api/live/status/clear")
def api_live_status_clear():
    live.clear_status()
    return live.snapshot()


@app.post("/api/live/event")
def api_live_event(req: LiveEventReq, request: Request):
    _check_token(req.token or request.headers.get("x-k95-token", ""))
    return {"ok": True, **live.add_event(req.title, req.text, req.color, req.icon, req.ttl_min, req.priority, req.source)}


@app.get("/api/live/event")
def api_live_event_get(title: str, text: str = "", color: str = "#38bdf8", icon: str = "bell",
                       ttl_min: Optional[float] = None, priority: str = "normal", source: str = "", token: str = ""):
    """Simple trigger for tools that can only open a URL (Stream Deck, browser bookmarks, curl)."""
    _check_token(token)
    return {"ok": True, **live.add_event(title, text, color, icon, ttl_min, priority, source)}


@app.post("/api/live/event/clear")
def api_live_event_clear():
    live.clear_events()
    return live.snapshot()


@app.post("/api/live/push-now")
def api_live_push_now():
    live.force_push()
    return live.snapshot()
