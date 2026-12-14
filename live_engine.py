"""
K95 silent live mode engine.

Not a per-second live view (that would wear out the display flash). Instead it is
event-driven: a scene is written only when something meaningful changes, and every
write goes through a flash budget (minimum interval + daily cap).

Scene priority (highest first):
  external event > alert > break reminder > game session/summary > status > music
  > countdown > system monitor > idle
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import json
import os
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional

import psutil

import live_scenes as S

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE_DIR, "live_settings.json")
STATE_FILE = os.path.join(BASE_DIR, "live_state.json")
FRAME_FILE = os.path.join(BASE_DIR, "live_last_frame.bin")

DEFAULT_SETTINGS = {
    "enabled": False,
    "accent": "#e8d5b7",
    "lang": "de",  # language of the texts shown on the keyboard (de/en)
    "min_interval_sec": 300,      # normal changes at most every 5 min
    "daily_cap": 120,             # hard cap of display writes per day
    "event_bypass_interval": True,  # external events / alerts / manual status ignore the interval (not the cap)
    "scenes": {
        "monitor": True,
        "game": True,
        "status": True,
        "events": True,
        "alerts": True,
        "music": False,
        "countdown": False,
    },
    "monitor_step": 10,           # rounding of CPU/GPU/RAM in %
    "game_extra_exes": "",        # comma separated, e.g. "javaw.exe, mygame.exe"
    "game_summary_min": 20,       # how long the summary stays
    "break_after_min": 120,       # break reminder after N minutes of play (0 = off)
    "alert_gpu_temp": 85,
    "alert_ram_pct": 92,
    "alert_disk_free_pct": 8,
    "countdown_label": "Feierabend",
    "countdown_time": "17:00",
    "event_default_ttl_min": 15,
    "api_token": "",              # optional: required for /api/live/event if set
    "hotkeys": False,             # Ctrl+Alt+1..5 status presets, Ctrl+Alt+0 clear
    # 0x0B while the GIF view is shown makes the module draw clock-page icons (battery, speaker)
    # over the GIF until the volume wheel is turned or the view is changed. Off by default.
    "clock_sync_hourly": False,
}

GAME_PATH_HINTS = ["\\steamapps\\common\\", "\\epic games\\", "\\xboxgames\\", "\\riot games\\",
                   "\\gog galaxy\\games\\", "\\ubisoft game launcher\\games\\", "\\ea games\\",
                   "\\battle.net\\", "\\blizzard\\", "\\games\\"]
GAME_EXCLUDE = ["launcher", "crash", "helper", "steamwebhelper", "easyanticheat", "battleye", "updater",
                "unitycrash", "redist", "setup", "installer", "overlay", "epicgameslauncher", "riotclient",
                "battle.net", "agent", "service"]
KNOWN_GAME_EXES = ["cs2.exe", "valorant-win64-shipping.exe", "fortniteclient-win64-shipping.exe", "r5apex.exe",
                   "league of legends.exe", "dota2.exe", "overwatch.exe", "rocketleague.exe", "gta5.exe",
                   "eldenring.exe", "cyberpunk2077.exe", "minecraft.windows.exe", "javaw.exe_minecraft"]


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ---------- Windows helpers (ctypes only, no extra packages) ----------

user32 = ctypes.windll.user32


def _spotify_title() -> Optional[str]:
    """Spotify desktop shows 'Artist - Title' as window title while playing."""
    pids = {p.info["pid"] for p in psutil.process_iter(["pid", "name"]) if (p.info["name"] or "").lower() == "spotify.exe"}
    if not pids:
        return None
    found: List[str] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                t = buf.value
                if " - " in t and not t.lower().startswith("spotify"):
                    found.append(t)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


class HotkeyThread(threading.Thread):
    """Global hotkeys Ctrl+Alt+1..5 (status presets) and Ctrl+Alt+0 (clear)."""
    MOD = 0x0001 | 0x0002 | 0x4000  # ALT | CONTROL | NOREPEAT

    def __init__(self, on_key: Callable[[int], None]):
        super().__init__(daemon=True)
        self.on_key = on_key
        self.tid = None
        self.registered: List[int] = []

    def run(self):
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        for i in range(0, 6):
            if user32.RegisterHotKey(None, 0x4B00 + i, self.MOD, 0x30 + i):
                self.registered.append(i)
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                try:
                    self.on_key(msg.wParam - 0x4B00)
                except Exception:
                    pass
        for i in self.registered:
            user32.UnregisterHotKey(None, 0x4B00 + i)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)  # WM_QUIT


# ---------- engine ----------

class LiveEngine:
    TICK_SEC = 5

    def __init__(self, core, telemetry, upload_state: Dict):
        self.core = core
        self.telemetry = telemetry
        self.upload_state = upload_state
        self.settings = {**DEFAULT_SETTINGS, **_load_json(SETTINGS_FILE, {})}
        self.settings["scenes"] = {**DEFAULT_SETTINGS["scenes"], **self.settings.get("scenes", {})}
        st = _load_json(STATE_FILE, {})
        self.state = {
            "sector_writes": st.get("sector_writes", [0] * 16),
            "total_writes": st.get("total_writes", 0),
            "day": st.get("day", ""),
            "writes_today": st.get("writes_today", 0),
            "history": st.get("history", []),  # [ [iso, scene, sectors, ms], ... ] last 50
        }
        try:
            with open(FRAME_FILE, "rb") as f:
                self.last_raw: Optional[bytes] = f.read() or None
        except Exception:
            self.last_raw = None
        self.seen_upload_seq = core.full_upload_seq
        self.last_sig = None
        self.last_scene = ""
        self.last_push_ts = 0.0
        self.last_error = ""
        self.pending_reason = ""
        self.last_clock_sync = 0.0
        # live inputs
        self.status: Optional[Dict] = None
        self.events: List[Dict] = []
        self.game: Optional[Dict] = None
        self.game_summary: Optional[Dict] = None
        self.break_shown_for: Optional[str] = None
        self.alerts: Dict[str, Dict] = {}
        self.music: Optional[Dict] = None
        self._game_scan_ts = 0.0
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._hotkeys: Optional[HotkeyThread] = None
        self.last_stats: Dict = {}
        if self.settings["enabled"]:
            self.start()
        self._apply_hotkeys()

    # ----- lifecycle -----
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def set_enabled(self, on: bool):
        self.settings["enabled"] = bool(on)
        _save_json(SETTINGS_FILE, self.settings)
        self.start() if on else self.stop()

    def update_settings(self, patch: Dict):
        with self._lock:
            scenes = patch.pop("scenes", None)
            for k, v in patch.items():
                if k in DEFAULT_SETTINGS and k not in ("enabled",):
                    self.settings[k] = v
            if isinstance(scenes, dict):
                self.settings["scenes"].update({k: bool(v) for k, v in scenes.items() if k in DEFAULT_SETTINGS["scenes"]})
            self.settings["min_interval_sec"] = max(60, int(self.settings["min_interval_sec"]))
            self.settings["daily_cap"] = max(1, min(1000, int(self.settings["daily_cap"])))
            _save_json(SETTINGS_FILE, self.settings)
        self._apply_hotkeys()
        self._wake.set()

    def _apply_hotkeys(self):
        want = bool(self.settings.get("hotkeys"))
        if want and not self._hotkeys:
            self._hotkeys = HotkeyThread(self._on_hotkey)
            self._hotkeys.start()
        elif not want and self._hotkeys:
            self._hotkeys.stop()
            self._hotkeys = None

    def _on_hotkey(self, idx: int):
        if idx == 0:
            self.clear_status()
        elif 1 <= idx <= len(S.STATUS_PRESETS):
            self.set_status(preset=S.status_presets()[idx - 1]["id"])

    # ----- inputs (API) -----
    def set_status(self, preset: Optional[str] = None, label: str = "", sub: str = "", color: str = "", icon: str = "dot"):
        p = next((x for x in S.status_presets() if x["id"] == preset), None)
        self.status = {
            "label": label or (p["label"] if p else "STATUS"),
            "sub": sub if (sub or not p) else p["sub"],
            "color": color or (p["color"] if p else "#38bdf8"),
            "icon": (p["icon"] if p and icon == "dot" else icon),
            "since": datetime.datetime.now(),
            "manual": True,
        }
        self.pending_reason = "status"
        self._wake.set()

    def clear_status(self):
        self.status = None
        self.pending_reason = "status"
        self._wake.set()

    def add_event(self, title: str, text: str = "", color: str = "#38bdf8", icon: str = "bell",
                  ttl_min: Optional[float] = None, priority: str = "normal", source: str = "") -> Dict:
        ev = {
            "id": uuid.uuid4().hex[:8],
            "title": title[:60] or S.tr("Meldung", "Message"),
            "text": text[:200],
            "color": color or "#38bdf8",
            "icon": icon if icon in S.ICONS else "bell",
            "source": source[:20],
            "priority": "high" if priority == "high" else "normal",
            "at": datetime.datetime.now(),
            "until": time.time() + 60 * float(ttl_min if ttl_min else self.settings["event_default_ttl_min"]),
        }
        with self._lock:
            self.events.append(ev)
            self.events = self.events[-10:]
        self.pending_reason = "event"
        self._wake.set()
        return {"id": ev["id"]}

    def clear_events(self):
        with self._lock:
            self.events = []
        self._wake.set()

    def force_push(self):
        self.pending_reason = "force"
        self._wake.set()

    # ----- watchers -----
    def _scan_game(self, stats: Dict):
        if not self.settings["scenes"]["game"]:
            self.game = None
            return
        now = time.time()
        if now - self._game_scan_ts >= 10:
            self._game_scan_ts = now
            extra = [x.strip().lower() for x in self.settings.get("game_extra_exes", "").split(",") if x.strip()]
            best = None
            for p in psutil.process_iter(["pid", "name", "exe", "memory_info"]):
                try:
                    name = (p.info["name"] or "").lower()
                    exe_orig = (p.info["exe"] or "").replace("/", "\\")
                    exe = exe_orig.lower()
                    rss = p.info["memory_info"].rss if p.info["memory_info"] else 0
                except Exception:
                    continue
                if not name.endswith(".exe") or any(x in name for x in GAME_EXCLUDE):
                    continue
                hit = name in extra or name in KNOWN_GAME_EXES or (rss > 400 * 1024 ** 2 and any(h in exe for h in GAME_PATH_HINTS))
                if hit and (best is None or rss > best[2]):
                    best = (name, exe_orig, rss)
            if best:
                name, exe, _ = best
                title = os.path.splitext(name)[0]
                marker = "\\steamapps\\common\\"
                if marker in exe.lower():
                    i = exe.lower().index(marker) + len(marker)
                    title = exe[i:].split("\\")[0]
                title = title.replace("-Win64-Shipping", "").replace("-win64-shipping", "").replace("_", " ").strip()[:24]
                if not self.game or self.game["exe"] != name:
                    self.game = {"exe": name, "title": title, "start": datetime.datetime.now(), "seen": now,
                                 "peak_temp": 0, "peak_cpu": 0, "gpu_sum": 0, "samples": 0}
                    self.game_summary = None
                    self.break_shown_for = None
                    self.pending_reason = "game"
                else:
                    self.game["seen"] = now
            elif self.game and now - self.game["seen"] > 30:
                g = self.game
                mins = int((datetime.datetime.now() - g["start"]).total_seconds() // 60)
                if mins >= 3:
                    self.game_summary = {
                        "title": g["title"], "minutes": mins, "peak_temp": g["peak_temp"],
                        "avg_gpu": int(g["gpu_sum"] / max(1, g["samples"])), "peak_cpu": g["peak_cpu"],
                        "ended": datetime.datetime.now(),
                        "until": now + 60 * self.settings["game_summary_min"],
                    }
                self.game = None
                self.pending_reason = "game"
        if self.game:
            g = self.game
            g["peak_temp"] = max(g["peak_temp"], stats.get("gpu_temp", 0))
            g["peak_cpu"] = max(g["peak_cpu"], stats.get("cpu_pct", 0))
            g["gpu_sum"] += stats.get("gpu_pct", 0)
            g["samples"] += 1

    def _check_alerts(self, stats: Dict):
        if not self.settings["scenes"]["alerts"]:
            self.alerts = {}
            return
        s = self.settings
        checks = {
            "gpu_temp": (stats.get("gpu_temp", 0), s["alert_gpu_temp"], S.tr("GPU-Temperatur", "GPU temperature"), "{}°C", S.tr("Lüfter / Last prüfen", "Check fans / load")),
            "ram": (stats.get("ram_pct", 0), s["alert_ram_pct"], S.tr("Arbeitsspeicher", "Memory"), "{}%", S.tr("Programme schließen", "Close some programs")),
        }
        try:
            du = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
            free = int(100 - du.percent)
            checks["disk"] = (100 - free, 100 - s["alert_disk_free_pct"], S.tr("Laufwerk C: fast voll", "Drive C: almost full"), S.tr("{}% belegt", "{}% used"), S.tr(f"nur noch {free}% frei", f"only {free}% free"))
        except Exception:
            pass
        for key, (val, limit, title, fmt, hint) in checks.items():
            if not limit:
                continue
            active = key in self.alerts
            if not active and val >= limit:
                self.alerts[key] = {"title": title, "value": fmt.format(val), "hint": hint, "at": datetime.datetime.now()}
                self.pending_reason = "alert"
            elif active and val < limit - 5:
                del self.alerts[key]
                self.pending_reason = "alert"

    def _check_music(self):
        if not self.settings["scenes"]["music"]:
            self.music = None
            return
        t = _spotify_title()
        if t:
            artist, _, title = t.partition(" - ")
            if not self.music or self.music["raw"] != t:
                self.music = {"raw": t, "artist": artist.strip(), "title": title.strip(), "at": datetime.datetime.now()}
        else:
            self.music = None

    # ----- scene choice -----
    def _choose(self, stats: Dict):
        """Returns (scene_id, signature, render_fn, urgent)."""
        now = time.time()
        acc = self.settings["accent"]
        sc = self.settings["scenes"]
        with self._lock:
            self.events = [e for e in self.events if e["until"] > now]
            ev = self.events[-1] if (self.events and sc["events"]) else None
        if ev:
            return ("event", ("event", ev["id"]),
                    lambda: S.scene_event(ev["title"], ev["text"], ev["color"], ev["icon"], ev["at"], ev["source"]), True)
        if self.alerts:
            k = sorted(self.alerts)[0]
            a = self.alerts[k]
            return ("alert", ("alert", k), lambda: S.scene_alert(a["title"], a["value"], a["hint"], a["at"]), True)
        if self.game:
            g = self.game
            mins = int((datetime.datetime.now() - g["start"]).total_seconds() // 60)
            ba = int(self.settings["break_after_min"] or 0)
            if ba and mins >= ba and self.break_shown_for != g["exe"] + str(mins // ba):
                key = g["exe"] + str(mins // ba)
                return ("break", ("break", key), lambda: (setattr(self, "break_shown_for", key), S.scene_break(g["title"], mins))[1], False)
            return ("game", ("game", g["exe"], g["start"].isoformat()), lambda: S.scene_game_start(g["title"], g["start"]), False)
        gs = self.game_summary
        if gs and gs["until"] > now:
            return ("summary", ("summary", gs["ended"].isoformat()),
                    lambda: S.scene_game_summary(gs["title"], gs["minutes"], gs["peak_temp"], gs["avg_gpu"], gs["peak_cpu"], gs["ended"]), False)
        if self.status and sc["status"]:
            st = self.status
            return ("status", ("status", st["label"], st["since"].isoformat()),
                    lambda: S.scene_status(st["label"], st["sub"], st["color"], st["icon"], st["since"]), True)
        if self.music:
            m = self.music
            return ("music", ("music", m["raw"]), lambda: S.scene_music(m["artist"], m["title"], at=m["at"]), False)
        if sc["countdown"]:
            try:
                hh, mm = [int(x) for x in self.settings["countdown_time"].split(":")]
                n = datetime.datetime.now()
                target = n.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if target > n - datetime.timedelta(minutes=30):
                    rest = int((target - n).total_seconds() // 60)
                    bucket = max(0, int(round(rest / 30)))
                    lab = self.settings["countdown_label"]
                    return ("countdown", ("countdown", lab, target.isoformat(), bucket),
                            lambda: S.scene_countdown(lab, target, accent=acc), False)
            except Exception:
                pass
        if sc["monitor"]:
            step = int(self.settings["monitor_step"] or 10)
            b = lambda v: int(min(100, max(0, round(v / step) * step)))
            sig = ("monitor", b(stats["cpu_pct"]), b(stats["gpu_pct"]), b(stats["ram_pct"]), stats.get("gpu_temp", 0) // 10)
            return ("monitor", sig, lambda: S.scene_monitor(stats, acc, step), False)
        return ("idle", ("idle",), lambda: S.scene_idle(accent=acc), False)

    # ----- budget -----
    def _roll_day(self):
        today = datetime.date.today().isoformat()
        if self.state["day"] != today:
            self.state["day"] = today
            self.state["writes_today"] = 0

    def budget(self) -> Dict:
        self._roll_day()
        sw = self.state["sector_writes"]
        hist = self.state["history"]
        rate = 0.0
        if len(hist) >= 2:
            t0 = datetime.datetime.fromisoformat(hist[0][0])
            t1 = datetime.datetime.fromisoformat(hist[-1][0])
            # at least one day, so a burst of test updates is not extrapolated to a whole day
            days = max((t1 - t0).total_seconds() / 86400, 1.0)
            rate = len(hist) / days
        mx = max(sw) if sw else 0

        def life(cycles):
            if rate <= 0:
                return None
            return round((cycles - mx) / rate / 365, 1)

        nxt = max(0, int(self.last_push_ts + self.settings["min_interval_sec"] - time.time()))
        return {
            "writes_today": self.state["writes_today"], "daily_cap": self.settings["daily_cap"],
            "total_writes": self.state["total_writes"], "sector_writes": sw, "max_sector_writes": mx,
            "writes_per_day": round(rate, 1), "years_at_10k": life(10_000), "years_at_100k": life(100_000),
            "next_allowed_in_sec": nxt,
        }

    # ----- main loop -----
    def _loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as e:
                self.last_error = str(e)[:200]
            self._wake.wait(self.TICK_SEC)
            self._wake.clear()

    def _tick(self):
        stats = self.telemetry.sample()
        self.last_stats = stats
        self._scan_game(stats)
        self._check_alerts(stats)
        self._check_music()
        if self.core.full_upload_seq != self.seen_upload_seq:  # someone uploaded a GIF the normal way
            self.seen_upload_seq = self.core.full_upload_seq
            self.last_raw = self.core.full_upload_frame0
            self.last_sig = None
        if self.settings["clock_sync_hourly"] and time.time() - self.last_clock_sync > 3600:
            try:
                self.core.sync_screen_time_stats(cpu_pct=stats["cpu_pct"], ram_pct=stats["ram_pct"], vol_pct=50)
                self.last_clock_sync = time.time()
            except Exception:
                pass
        lang = self.settings.get("lang", "de")
        with S.RENDER_LOCK:
            S.LANG = lang
            scene, sig, render, urgent = self._choose(stats)
        sig = (sig, lang)
        force = self.pending_reason == "force"
        if sig == self.last_sig and not force:
            return
        self._roll_day()
        if self.state["writes_today"] >= self.settings["daily_cap"]:
            self.last_error = S.tr("Tageslimit erreicht – keine weiteren Display-Updates heute.", "Daily cap reached – no more display updates today.")
            return
        wait = self.last_push_ts + self.settings["min_interval_sec"] - time.time()
        bypass = force or (urgent and self.settings["event_bypass_interval"])
        if wait > 0 and not bypass:
            return
        if self.upload_state.get("uploading"):
            return
        with S.RENDER_LOCK:
            S.LANG = lang
            img = render()
        self.upload_state["uploading"] = True
        try:
            res = self.core.silent_update_frame(img, self.last_raw)
        finally:
            self.upload_state["uploading"] = False
        self.pending_reason = ""
        self.last_raw = res["raw"]
        self.last_sig = sig
        self.last_scene = scene
        self.last_error = ""
        if res["sectors"]:
            self.last_push_ts = time.time()
            for s in res["sectors"]:
                self.state["sector_writes"][s] += 1
            self.state["total_writes"] += 1
            self.state["writes_today"] += 1
            self.state["history"] = (self.state["history"] + [[datetime.datetime.now().isoformat(timespec="seconds"), scene, len(res["sectors"]), res["ms"]]])[-50:]
            self.upload_state["last_design"] = f"live:{scene}"
            self.upload_state["last_time"] = datetime.datetime.now().strftime("%H:%M:%S")
            with open(FRAME_FILE, "wb") as f:
                f.write(self.last_raw)
            _save_json(STATE_FILE, self.state)

    # ----- previews / state for the UI -----
    def snapshot(self) -> Dict:
        now = datetime.datetime.now()
        return {
            "settings": self.settings,
            "running": bool(self._thread and self._thread.is_alive() and not self._stop.is_set()),
            "last_scene": self.last_scene,
            "last_error": self.last_error,
            "budget": self.budget(),
            "history": self.state["history"][-12:][::-1],
            "status": {k: (v.isoformat() if isinstance(v, datetime.datetime) else v) for k, v in self.status.items()} if self.status else None,
            "game": {"title": self.game["title"], "start": self.game["start"].strftime("%H:%M"),
                     "minutes": int((now - self.game["start"]).total_seconds() // 60)} if self.game else None,
            "music": {"artist": self.music["artist"], "title": self.music["title"]} if self.music else None,
            "alerts": [{"title": a["title"], "value": a["value"]} for a in self.alerts.values()],
            "events": [{"id": e["id"], "title": e["title"], "until": datetime.datetime.fromtimestamp(e["until"]).strftime("%H:%M")} for e in self.events],
            "status_presets": S.status_presets(),
        }

    def previews(self, lang: Optional[str] = None) -> List[Dict]:
        with S.RENDER_LOCK:
            S.LANG = lang if lang in ("de", "en") else self.settings.get("lang", "de")
            return self._previews()

    def _previews(self) -> List[Dict]:
        tr = S.tr
        st = self.last_stats or self.telemetry.sample()
        now = datetime.datetime.now()
        acc = self.settings["accent"]
        try:
            hh, mm = [int(x) for x in self.settings["countdown_time"].split(":")]
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if target <= now:
                target = (now + datetime.timedelta(hours=2, minutes=30)).replace(second=0, microsecond=0)
        except Exception:
            target = now + datetime.timedelta(hours=2)
        return [
            ("monitor", tr("Ruhiger Monitor", "Calm monitor"), tr("CPU/GPU/RAM gerundet, nur bei echten Sprüngen", "CPU/GPU/RAM rounded, redrawn only on real changes"), S.scene_monitor(st, acc, int(self.settings["monitor_step"]))),
            ("game", tr("Game-Session", "Game session"), tr("Erkennt Spiele automatisch: Start-Schild …", "Detects games automatically: start sign …"), S.scene_game_start("Cyberpunk 2077", now - datetime.timedelta(minutes=42))),
            ("summary", tr("Session-Bilanz", "Session summary"), tr("… und nach dem Spiel die Bilanz", "… and a summary after playing"), S.scene_game_summary("Cyberpunk 2077", 107, 76, 81, 64, now)),
            ("break", tr("Pausen-Erinnerung", "Break reminder"), tr("Nach X Minuten Spielzeit", "After N minutes of play"), S.scene_break("Cyberpunk 2077", 120)),
            ("status", tr("Statusschild", "Status sign"), tr("Nicht stören, Meeting … per Klick/Hotkey", "Do not disturb, meeting … by click or hotkey"), S.scene_status(tr("NICHT STÖREN", "DO NOT DISTURB"), tr("Bitte später wiederkommen", "Please come back later"), "#ef4444", "dot", now)),
            ("event", tr("Externe Meldung", "External message"), tr("Webhook von Home Assistant, Skripten, Stream Deck", "Webhook from Home Assistant, scripts, Stream Deck"), S.scene_event(tr("Waschmaschine fertig", "Washing machine done"), tr("Programm Baumwolle 60° ist durch.", "Cotton 60° programme has finished."), "#38bdf8", "bell", now, "Home Assistant")),
            ("alert", tr("Wächter", "Watchdog"), tr("Warnt bei GPU-Hitze, vollem RAM oder Laufwerk", "Warns on GPU heat, full RAM or a full drive"), S.scene_alert(tr("GPU-Temperatur", "GPU temperature"), "88°C", tr("Lüfter / Last prüfen", "Check fans / load"), now)),
            ("music", "Now Playing", tr("Spotify-Titel bei Trackwechsel", "Spotify title on track change"), S.scene_music("Daft Punk", "Harder, Better, Faster, Stronger", at=now)),
            ("countdown", "Countdown", tr("Zielzeit + Restzeit (30-Min-Schritte)", "Target time + time left (30-min steps)"), S.scene_countdown(tr("Feierabend", "Home time") if self.settings["countdown_label"] == "Feierabend" else self.settings["countdown_label"], target, now, acc)),
        ]
