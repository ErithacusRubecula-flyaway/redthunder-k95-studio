"""
RedThunder K95 Unified Safe Core Driver — Supports BOTH:
  - 2.4 GHz Wireless Dongle (VID 0x258A / PID 0x0150, CDev3632, 20-byte In/Out, Report ID 0x13)
  - USB Wired Mode          (VID 0x258A / PID 0x019D, CDevG5KB, 520-byte Feature, Report ID 0x09)

Strict Safety Rules:
  - ResetDevice (Wired 0x11, Wireless 0x06) and Firmware Flash are HARD BLOCKED.
  - Every write to LED config (0x04) uses Read-Modify-Write preserving the 0x5AA5 signature.
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import json
import os
import re
import struct
import threading
import time
from typing import Dict, List, Optional, Tuple

from PIL import Image

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32

VID = 0x258A
PID_WIRED = 0x019D
PID_WIRELESS = 0x0150

LED_COUNT = 126
RGB_FRAME_LEN = LED_COUNT * 3  # 378 bytes planar (126*R, 126*G, 126*B)
SCREEN_W, SCREEN_H = 240, 135
MAX_SCREEN_FRAMES = 40

LIGHT_HW = [1, 5, 10, 15, 20]
SPEED_HW = [0, 1, 2, 3, 4]
KB_INI_PATH = r"C:\Program Files (x86)\RedThunder K95\Dev\kb\K95\KB.ini"

# Key Zone Definitions (K1..K96 from KB.ini)
ZONES = {
    "frow": {"K1","K2","K3","K4","K5","K6","K7","K8","K9","K10","K11","K12","K13","K94"},
    "arrows": {"K78","K88","K89","K90"},
    "numpad": {"K28","K29","K30","K31","K46","K47","K48","K49","K63","K64","K65","K79","K80","K81","K91","K92","K93"},
}

HW_LED_MODES = [
    {"index": 0,  "hw": 1,  "name": "Dauerlicht"},
    {"index": 1,  "hw": 2,  "name": "Atmen"},
    {"index": 2,  "hw": 3,  "name": "Regenbogen"},
    {"index": 3,  "hw": 4,  "name": "Wegblitzen"},
    {"index": 4,  "hw": 5,  "name": "Regentropfen"},
    {"index": 5,  "hw": 6,  "name": "Regenbogen-Rad"},
    {"index": 6,  "hw": 7,  "name": "Wellen-Leuchten"},
    {"index": 7,  "hw": 8,  "name": "Sternfunkeln"},
    {"index": 8,  "hw": 9,  "name": "Schatten-Ausblenden"},
    {"index": 9,  "hw": 10, "name": "Retro-Schlange"},
    {"index": 10, "hw": 11, "name": "Neon-Strom"},
    {"index": 11, "hw": 12, "name": "Reaktion (Tippen)"},
    {"index": 12, "hw": 13, "name": "Sinus-Welle"},
    {"index": 13, "hw": 14, "name": "Scanner"},
    {"index": 14, "hw": 15, "name": "Windmühle"},
    {"index": 15, "hw": 16, "name": "Bunter Wasserfall"},
    {"index": 16, "hw": 17, "name": "Aufblühen"},
    {"index": 17, "hw": 18, "name": "Rotierender Sturm"},
    {"index": 18, "hw": 21, "name": "Benutzerdefiniert", "is_custom": True},
]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD), ("Reserved", ctypes.c_void_p)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT), ("VersionNumber", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wt.USHORT), ("UsagePage", wt.USHORT),
        ("InputReportByteLength", wt.USHORT), ("OutputReportByteLength", wt.USHORT),
        ("FeatureReportByteLength", wt.USHORT), ("Reserved", wt.USHORT * 17),
        ("NumberLinkCollectionNodes", wt.USHORT), ("NumberInputButtonCaps", wt.USHORT),
        ("NumberInputValueCaps", wt.USHORT), ("NumberInputDataIndices", wt.USHORT),
        ("NumberOutputButtonCaps", wt.USHORT), ("NumberOutputValueCaps", wt.USHORT),
        ("NumberOutputDataIndices", wt.USHORT), ("NumberFeatureButtonCaps", wt.USHORT),
        ("NumberFeatureValueCaps", wt.USHORT), ("NumberFeatureDataIndices", wt.USHORT),
    ]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
        ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE),
    ]


def parse_kb_layout(ini_path: str = KB_INI_PATH) -> List[Dict]:
    keys = []
    in_key = False
    last_c = ""
    if not os.path.exists(ini_path):
        return keys
    with open(ini_path, "r", encoding="latin-1") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("["):
                in_key = (line.upper() == "[KEY]")
                continue
            if not in_key:
                continue
            if line.startswith(";"):
                last_c = line[1:].strip()
                continue
            m = re.match(r"^(K\d+)\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*[^,]+,\s*[^,]+,\s*[^,]+,\s*(\d+)", line)
            if m:
                kid = m.group(1)
                x1, y1, x2, y2, led = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6))
                if x2 <= x1 or y2 <= y1:
                    continue
                zone = "main"
                for zname, zset in ZONES.items():
                    if kid in zset:
                        zone = zname
                        break
                keys.append({"id": kid, "label": last_c or kid, "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1, "led": led, "zone": zone})
    return keys


def _find_hid_interface(pid: int, up: int, usage: int, feat_len: Optional[int] = None, io_len: Optional[int] = None):
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    hDevInfo = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
    idx = 0
    pid_str = f"vid_{VID:04x}&pid_{pid:04x}"
    try:
        while True:
            did = SP_DEVICE_INTERFACE_DATA(cbSize=ctypes.sizeof(SP_DEVICE_INTERFACE_DATA))
            if not setupapi.SetupDiEnumDeviceInterfaces(ctypes.c_void_p(hDevInfo), None, ctypes.byref(guid), idx, ctypes.byref(did)):
                break
            idx += 1
            req = wt.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hDevInfo), ctypes.byref(did), None, 0, ctypes.byref(req), None)
            buf = ctypes.create_string_buffer(req.value)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hDevInfo), ctypes.byref(did), buf, req.value, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            if pid_str not in path.lower():
                continue
            kernel32.CreateFileW.restype = ctypes.c_void_p
            h = kernel32.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)
            if h in (-1, 0xFFFFFFFFFFFFFFFF, None):
                continue
            attrs = HIDD_ATTRIBUTES(Size=ctypes.sizeof(HIDD_ATTRIBUTES))
            hid.HidD_GetAttributes(ctypes.c_void_p(h), ctypes.byref(attrs))
            ppd = ctypes.c_void_p()
            caps = HIDP_CAPS()
            if hid.HidD_GetPreparsedData(ctypes.c_void_p(h), ctypes.byref(ppd)):
                hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(ppd)
            ok = (caps.UsagePage == up and caps.Usage == usage)
            if feat_len is not None:
                ok = ok and (caps.FeatureReportByteLength == feat_len)
            if io_len is not None:
                ok = ok and (caps.InputReportByteLength == io_len and caps.OutputReportByteLength == io_len)
            if ok:
                return h, attrs.VersionNumber, path
            kernel32.CloseHandle(ctypes.c_void_p(h))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(hDevInfo))
    return None


class K95Core:
    """Unified transport for RedThunder K95 (auto-selects active 2.4GHz or Wired channel)."""

    def __init__(self):
        self._lock = threading.RLock()
        self.full_upload_frame0: Optional[bytes] = None
        self.full_upload_seq = 0
        self._handle: Optional[int] = None
        self.transport: Optional[str] = None  # "wireless" or "wired"
        self.fw_version: int = 0
        self.keys = parse_kb_layout()
        if not self.keys:
            # optional local copy of the vendor KB.ini (not part of the repo)
            alt = os.environ.get("K95_KB_INI") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "RedThunder_K95", "Dev", "kb", "K95", "KB.ini")
            self.keys = parse_kb_layout(alt)

    def close(self):
        with self._lock:
            if self._handle is not None:
                kernel32.CloseHandle(ctypes.c_void_p(self._handle))
                self._handle = None
                self.transport = None

    def connect(self, prefer: str = "auto") -> str:
        """Connect to K95. prefer='auto'|'wireless'|'wired'. Returns active transport name."""
        with self._lock:
            self.close()
            order = ["wireless", "wired"] if prefer in ("auto", "wireless") else ["wired", "wireless"]
            for mode in order:
                if mode == "wireless":
                    res = _find_hid_interface(PID_WIRELESS, 0xFF02, 0x0002, io_len=20)
                    if res:
                        self._handle, self.fw_version, _ = res
                        self.transport = "wireless"
                        # Verify keyboard actually responds over 2.4GHz (not asleep/switched off)
                        try:
                            cfg = self.read_led_cfg()
                            if cfg[0x7E] == 0x5A and cfg[0x7F] == 0xA5:
                                return "wireless"
                        except Exception:
                            self.close()
                else:
                    res = _find_hid_interface(PID_WIRED, 0xFF02, 0x0002, feat_len=520)
                    if res:
                        self._handle, self.fw_version, _ = res
                        self.transport = "wired"
                        try:
                            cfg = self.read_led_cfg()
                            if cfg[0x7E] == 0x5A and cfg[0x7F] == 0xA5:
                                return "wired"
                        except Exception:
                            self.close()
            raise RuntimeError("RedThunder K95 nicht erreichbar (weder 2,4 GHz noch Kabel aktiv).")

    # ---------- Low-level 2.4GHz (CDev3632, 20B In/Out, Report ID 0x13) ----------

    def _w_write_pkt(self, pkt: bytes, timeout_ms: int = 1000):
        evt = kernel32.CreateEventW(None, True, False, None)
        try:
            ov = OVERLAPPED(hEvent=evt)
            buf = (ctypes.c_ubyte * 20)(*pkt)
            nw = wt.DWORD(0)
            ok = kernel32.WriteFile(ctypes.c_void_p(self._handle), buf, 20, ctypes.byref(nw), ctypes.byref(ov))
            if not ok:
                if kernel32.GetLastError() == 997:
                    if kernel32.WaitForSingleObject(evt, timeout_ms) != 0:
                        kernel32.CancelIo(ctypes.c_void_p(self._handle))
                        raise TimeoutError("2.4GHz WriteFile timeout")
                    kernel32.GetOverlappedResult(ctypes.c_void_p(self._handle), ctypes.byref(ov), ctypes.byref(nw), False)
                else:
                    raise OSError(f"2.4GHz WriteFile err={kernel32.GetLastError()}")
        finally:
            kernel32.CloseHandle(evt)

    def _w_read_pkt(self, timeout_ms: int = 1500) -> Optional[bytes]:
        evt = kernel32.CreateEventW(None, True, False, None)
        try:
            ov = OVERLAPPED(hEvent=evt)
            buf = (ctypes.c_ubyte * 20)()
            nr = wt.DWORD(0)
            ok = kernel32.ReadFile(ctypes.c_void_p(self._handle), buf, 20, ctypes.byref(nr), ctypes.byref(ov))
            if not ok:
                if kernel32.GetLastError() == 997:
                    if kernel32.WaitForSingleObject(evt, timeout_ms) != 0:
                        kernel32.CancelIo(ctypes.c_void_p(self._handle))
                        return None
                    kernel32.GetOverlappedResult(ctypes.c_void_p(self._handle), ctypes.byref(ov), ctypes.byref(nr), False)
                else:
                    raise OSError(f"2.4GHz ReadFile err={kernel32.GetLastError()}")
            return bytes(buf[:20])
        finally:
            kernel32.CloseHandle(evt)

    @staticmethod
    def _w_make_pkt(cmd: int, total_pkts: int, pkt_idx: int, param: int, payload: bytes = b"") -> bytes:
        p = bytearray(20)
        p[0] = 0x13
        p[1] = cmd & 0xFF
        p[2] = total_pkts & 0xFF
        p[3] = pkt_idx & 0xFF
        p[4] = ((param & 0x0F) << 4) | (len(payload) & 0x0F)
        p[5 : 5 + len(payload)] = payload
        p[19] = sum(p[:19]) & 0xFF
        return bytes(p)

    def _w_read(self, cmd: int, param: int, total_len: int) -> bytes:
        assert cmd in {0x42, 0x44, 0x49}, f"Blocked wireless read cmd 0x{cmd:02X}"
        self._w_write_pkt(self._w_make_pkt(cmd, 1, 0, param, b""))
        total_pkts = (total_len + 13) // 14
        out = bytearray()
        got = 0
        for _ in range(total_pkts + 12):
            resp = self._w_read_pkt(timeout_ms=1500)
            if not resp:
                break
            if resp[0] == 0x13 and resp[1] == cmd:
                clen = resp[4] & 0x0F
                out.extend(resp[5 : 5 + clen])
                got += 1
                if len(out) >= total_len or got >= resp[2]:
                    break
        return bytes(out[:total_len])

    def _w_write(self, cmd: int, param: int, payload: bytes, delay_ms: int = 15):
        # STRICT SAFETY: 0x06 is ResetDevice on Wireless — NEVER allow!
        assert cmd in {0x02, 0x04, 0x09, 0x0B}, f"Blocked wireless write cmd 0x{cmd:02X}"
        total_len = len(payload)
        total_pkts = max(1, (total_len + 13) // 14)
        for pkt_idx in range(total_pkts):
            chunk = payload[pkt_idx * 14 : (pkt_idx + 1) * 14]
            pkt = self._w_make_pkt(cmd, total_pkts, pkt_idx, param, chunk)
            ok = False
            for _ in range(5):
                time.sleep(delay_ms / 1000.0)
                self._w_write_pkt(pkt)
                # Wait for matching ACK packet
                ack = self._w_read_pkt(timeout_ms=1500)
                if ack and ack[0] == 0x13 and ack[1] == cmd and ack[3] == (pkt_idx & 0xFF):
                    ok = True
                    break
            if not ok:
                raise TimeoutError(f"2.4GHz ACK timeout at cmd=0x{cmd:02X} pkt={pkt_idx}/{total_pkts}")

    # ---------- Low-level Wired (CDevG5KB, 520B Feature, Report ID 0x09) ----------

    def _u_read(self, cmd: int, param: int, total_len: int, delay_ms: int = 20) -> bytes:
        assert cmd in {0x82, 0x84, 0x86, 0x8A}, f"Blocked wired read cmd 0x{cmd:02X}"
        total_pkts = (total_len + 511) // 512
        out = bytearray()
        for pkt_idx in range(total_pkts):
            chunk = min(512, total_len - pkt_idx * 512)
            buf = (ctypes.c_ubyte * 520)()
            buf[0], buf[1], buf[2], buf[4], buf[5] = 0x09, cmd, param, total_pkts, pkt_idx
            buf[6], buf[7] = chunk & 0xFF, (chunk >> 8) & 0xFF
            time.sleep(delay_ms / 1000.0)
            if not hid.HidD_SetFeature(ctypes.c_void_p(self._handle), buf, 520):
                err = kernel32.GetLastError()
                self.close()
                raise OSError(f"Wired SetFeature(0x{cmd:02X}) err={err}")
            time.sleep(delay_ms / 1000.0)
            rbuf = (ctypes.c_ubyte * 520)()
            rbuf[0] = 0x09
            if not hid.HidD_GetFeature(ctypes.c_void_p(self._handle), rbuf, 520):
                err = kernel32.GetLastError()
                self.close()
                raise OSError(f"Wired GetFeature(0x{cmd:02X}) err={err}")
            out.extend(bytes(rbuf[8 : 8 + chunk]))
        return bytes(out)

    def _u_write(self, cmd: int, param: int, payload: bytes, delay_ms: int = 20):
        # STRICT SAFETY: 0x11 is ResetDevice on Wired — NEVER allow!
        assert cmd in {0x04, 0x06, 0x08, 0x0A, 0x0B, 0x0C, 0x0D}, f"Blocked wired write cmd 0x{cmd:02X}"
        total_len = len(payload)
        total_pkts = max(1, (total_len + 511) // 512)
        for pkt_idx in range(total_pkts):
            chunk = payload[pkt_idx * 512 : (pkt_idx + 1) * 512]
            buf = (ctypes.c_ubyte * 520)()
            buf[0], buf[1], buf[2], buf[4], buf[5] = 0x09, cmd, param, total_pkts, pkt_idx
            buf[6], buf[7] = len(chunk) & 0xFF, (len(chunk) >> 8) & 0xFF
            for i, b in enumerate(chunk):
                buf[8 + i] = b
            time.sleep(delay_ms / 1000.0)
            if not hid.HidD_SetFeature(ctypes.c_void_p(self._handle), buf, 520):
                err = kernel32.GetLastError()
                self.close()
                raise OSError(f"Wired SetFeature(0x{cmd:02X}) err={err}")

    def _with_retry(self, fn, prefer: str = "auto"):
        """Execute HID op; if handle became stale after unplug/switch, auto-reconnect once and retry."""
        try:
            if self._handle is None:
                self.connect(prefer=prefer)
            return fn()
        except (OSError, TimeoutError, RuntimeError):
            self.close()
            time.sleep(0.15)
            self.connect(prefer=prefer)
            return fn()

    # ---------- High-Level Unified Operations (works on BOTH 2.4GHz and Wired!) ----------

    def read_led_cfg(self) -> bytearray:
        with self._lock:
            for _ in range(3):
                raw = self._w_read(0x44, 0, 128) if self.transport == "wireless" else self._u_read(0x84, 0, 128)
                if len(raw) == 128 and raw[0x7E] == 0x5A and raw[0x7F] == 0xA5:
                    return bytearray(raw)
                time.sleep(0.05)
            raise RuntimeError(f"Ungültiges 128B LED-Profil ({self.transport})")

    def write_led_cfg(self, cfg: bytes):
        assert len(cfg) == 128 and cfg[0x7E] == 0x5A and cfg[0x7F] == 0xA5, "Refusing to write invalid LED cfg!"
        with self._lock:
            if self.transport == "wireless":
                self._w_write(0x04, 0, cfg)
            else:
                self._u_write(0x04, 0, cfg)

    def set_solid_mode(self, brightness_level: int = 4, color_slot: int = 6):
        """Set calm solid lighting (hw_mode=1 'Fest_an', slot 6 = White) permanently in Flash."""
        with self._lock:
            cfg = self.read_led_cfg()
            cfg[9] = 0       # not custom per-key
            cfg[10] = 1      # hw_mode 1 = Fest_an (Dauerlicht)
            cfg[0x38] = 0xFF
            cfg[0x39] = 0xFF
            b_lvl = max(0, min(4, brightness_level))
            cfg[0x3A] = LIGHT_HW[b_lvl]
            cfg[0x3B] = (0 << 4) | (color_slot & 0x0F)  # speed 0, color slot (6 = White)
            self.write_led_cfg(bytes(cfg))

    def set_custom_zones(self, zone_colors: Dict[str, Tuple[int, int, int]], brightness_level: int = 4):
        """
        Write persistent per-zone / per-key RGB to onboard Flash!
        zone_colors keys: 'main', 'frow', 'arrows', 'numpad' -> (R, G, B).
        Stays saved permanently across 2.4GHz, Bluetooth, and Wired!
        """
        buf = bytearray(RGB_FRAME_LEN)
        for k in self.keys:
            r, g, b = zone_colors.get(k["zone"], (0, 0, 0))
            idx = k["led"]
            if 0 <= idx < LED_COUNT:
                buf[idx] = max(0, min(255, int(r)))
                buf[LED_COUNT + idx] = max(0, min(255, int(g)))
                buf[2 * LED_COUNT + idx] = max(0, min(255, int(b)))

        with self._lock:
            if self.transport == "wireless":
                self._w_write(0x02, 0, bytes(buf))  # Wireless SetGame = 0x02!
            else:
                self._u_write(0x06, 0, bytes(buf))  # Wired SetGame = 0x06!
            time.sleep(0.08)
            cfg = self.read_led_cfg()
            cfg[9] = 1        # is_custom = 1 (Self-define / Gaoshou!)
            cfg[10] = 21      # LedOpt19 hw = 21
            cfg[0x38] = 0xFF
            cfg[0x39] = 0xFF
            slot = 0x3A + 18 * 2
            cfg[slot] = LIGHT_HW[max(0, min(4, brightness_level))]
            cfg[slot + 1] = 0
            self.write_led_cfg(bytes(cfg))

    def backup(self, path: str):
        cfg = self.read_led_cfg()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"transport": self.transport, "fw": f"0x{self.fw_version:04X}", "led_cfg_hex": cfg.hex()}, f, indent=2)

    def restore(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            b = json.load(f)
        self.write_led_cfg(bytes.fromhex(b["led_cfg_hex"]))

    # ---------- Sleep & Debounce (Onboard Flash) ----------

    def set_sleep_debounce(self, sleep_val: Optional[int] = None, debounce_val: Optional[int] = None):
        """Update sleep timeout (cfg[0x16]) and/or debounce (cfg[0x18]) permanently in Flash."""
        with self._lock:
            cfg = self.read_led_cfg()
            if sleep_val is not None:
                cfg[0x16] = max(0, min(255, int(sleep_val)))
            if debounce_val is not None:
                cfg[0x18] = max(1, min(30, int(debounce_val)))
            self.write_led_cfg(bytes(cfg))

    # ---------- 240x135 RGB565 TFT Display (USB Wired Mode) ----------

    def _u_read_input_ack(self, timeout_ms: int = 4000) -> Optional[bytes]:
        evt = kernel32.CreateEventW(None, True, False, None)
        try:
            for _ in range(4):
                ov = OVERLAPPED(hEvent=evt)
                kernel32.ResetEvent(evt)
                buf = (ctypes.c_ubyte * 8)()
                nr = wt.DWORD(0)
                ok = kernel32.ReadFile(ctypes.c_void_p(self._handle), buf, 8, ctypes.byref(nr), ctypes.byref(ov))
                if not ok:
                    if kernel32.GetLastError() == 997:
                        if kernel32.WaitForSingleObject(evt, timeout_ms) != 0:
                            kernel32.CancelIo(ctypes.c_void_p(self._handle))
                            return None
                        kernel32.GetOverlappedResult(ctypes.c_void_p(self._handle), ctypes.byref(ov), ctypes.byref(nr), False)
                    else:
                        return None
                raw = bytes(buf[:8])
                if raw[0] == 0xFF:
                    return None
                if raw[1] == 0x0A:
                    return raw
            return None
        finally:
            kernel32.CloseHandle(evt)

    @staticmethod
    def image_to_rgb565_be(img: Image.Image) -> bytes:
        img = img.convert("RGB").resize((SCREEN_W, SCREEN_H), Image.Resampling.LANCZOS)
        px = img.tobytes()
        out = bytearray(SCREEN_W * SCREEN_H * 2)
        j = 0
        for i in range(0, len(px), 3):
            val = ((px[i] >> 3) << 11) | ((px[i + 1] >> 2) << 5) | (px[i + 2] >> 3)
            out[j] = (val >> 8) & 0xFF
            out[j + 1] = val & 0xFF
            j += 2
        return bytes(out)

    def _u_set_gif_param(self, gif_idx: int, frame_num: int, delay_ms: int, flag: int) -> bool:
        b0 = ((flag & 0x03) << 6) | (gif_idx & 0x3F)
        payload = struct.pack("<BHH", b0, frame_num, delay_ms)
        self._u_write(0x0D, 0, payload, delay_ms=20)
        ack = self._u_read_input_ack(timeout_ms=5000)
        return ack is not None

    def _u_send_screen_frame(self, frame_idx: int, rgb565: bytes) -> bool:
        total = len(rgb565)
        pkt_idx = 0
        offset = 0
        while offset < total:
            chunk = min(512, total - offset)
            buf = (ctypes.c_ubyte * 520)()
            buf[0] = 0x09
            buf[1] = 0x0C
            buf[2] = 0x00
            buf[3] = frame_idx & 0xFF
            buf[4] = pkt_idx & 0xFF
            buf[5] = 0x00
            buf[6] = chunk & 0xFF
            buf[7] = (chunk >> 8) & 0xFF
            for i in range(chunk):
                buf[8 + i] = rgb565[offset + i]
            sent = False
            for _ in range(3):
                if hid.HidD_SetFeature(ctypes.c_void_p(self._handle), buf, 520):
                    sent = True
                    break
                time.sleep(0.05)
            if not sent:
                return False
            ack = self._u_read_input_ack(timeout_ms=4000)
            if ack is None:
                return False
            if ack[3] == 0 or ack[4] != (pkt_idx & 0xFF):
                time.sleep(0.025)
                continue
            offset += chunk
            pkt_idx += 1
        return True

    # ---------- Silent partial update (no "Loading %" screen) ----------
    # Verified 2026-12-14 (PROTOCOL.md §4.6): 0x0C packets WITHOUT a 0x0D start are written silently
    # into frame 0; a lone 0x0D commit (flag=0) reloads the GIF view. The module's flash erases in
    # 4 KB sectors = 8 packets, so only whole 8-packet groups are ever rewritten.

    SECTOR_BYTES = 4096
    FRAME_BYTES = SCREEN_W * SCREEN_H * 2          # 64800
    FRAME_PKTS = (FRAME_BYTES + 511) // 512        # 127
    FRAME_SECTORS = (FRAME_BYTES + 4095) // 4096   # 16

    def _u_drain_acks(self):
        while self._u_read_input_ack(timeout_ms=25):
            pass

    def _u_send_screen_packet(self, pkt_idx: int, rgb565: bytes, frame_idx: int = 0) -> bool:
        off = pkt_idx * 512
        chunk = rgb565[off: off + 512]
        buf = (ctypes.c_ubyte * 520)()
        buf[0], buf[1], buf[2], buf[3], buf[4], buf[5] = 0x09, 0x0C, 0x00, frame_idx & 0xFF, pkt_idx & 0xFF, 0x00
        buf[6], buf[7] = len(chunk) & 0xFF, (len(chunk) >> 8) & 0xFF
        for i, b in enumerate(chunk):
            buf[8 + i] = b
        for _ in range(4):
            if not hid.HidD_SetFeature(ctypes.c_void_p(self._handle), buf, 520):
                time.sleep(0.05)
                continue
            ack = self._u_read_input_ack(timeout_ms=1500)
            if ack is not None and ack[3] == 1 and ack[4] == (pkt_idx & 0xFF):
                return True
            time.sleep(0.03)
        return False

    @classmethod
    def changed_sectors(cls, new_raw: bytes, old_raw: Optional[bytes]) -> List[int]:
        if old_raw is None or len(old_raw) != len(new_raw):
            return list(range(cls.FRAME_SECTORS))
        S = cls.SECTOR_BYTES
        return [s for s in range(cls.FRAME_SECTORS) if new_raw[s * S:(s + 1) * S] != old_raw[s * S:(s + 1) * S]]

    def silent_update_frame(self, img: Image.Image, prev_raw: Optional[bytes] = None) -> dict:
        """Write only the changed 4 KB sectors of frame 0, then commit. No Loading screen.
        Returns {"raw": new rgb565, "sectors": [...], "ms": duration}. USB wired only.
        Note: the commit switches the keyboard to the GIF view and leaves a 1-frame GIF."""
        raw = self.image_to_rgb565_be(img)
        sectors = self.changed_sectors(raw, prev_raw)
        if not sectors:
            return {"raw": raw, "sectors": [], "ms": 0}

        def _do():
            if self.transport != "wired" or self._handle is None:
                if self.connect(prefer="wired") != "wired":
                    raise RuntimeError("Stilles Display-Update benötigt den USB-Kabel-Modus.")
            t0 = time.perf_counter()
            self._u_drain_acks()
            for s in sectors:
                for pkt in range(s * 8, min(s * 8 + 8, self.FRAME_PKTS)):
                    if not self._u_send_screen_packet(pkt, raw):
                        raise RuntimeError(f"Paket {pkt} wurde nicht bestätigt.")
            time.sleep(0.05)
            if not self._u_set_gif_param(0, 1, 120, flag=0):
                raise RuntimeError("Commit (0x0D flag=0) nicht bestätigt.")
            return {"raw": raw, "sectors": sectors, "ms": int((time.perf_counter() - t0) * 1000)}

        with self._lock:
            return self._with_retry(_do, prefer="wired")

    def upload_display_images(self, images: List[Image.Image], delay_ms: int = 120, gif_idx: int = 0) -> bool:
        """Upload 1..40 images (240x135 RGB565 Big-Endian) to K95 TFT Display (auto-reconnects Wired USB)."""
        images = images[:MAX_SCREEN_FRAMES]
        frames_raw = [self.image_to_rgb565_be(im) for im in images]
        n = len(frames_raw)
        delay_ms = max(40, min(5000, int(delay_ms)))

        def _do_upload():
            if self.transport != "wired" or self._handle is None:
                t = self.connect(prefer="wired")
                if t != "wired":
                    raise RuntimeError("Display-Upload benötigt den USB-Kabel-Modus (Schalter auf USB stellen).")
            started = False
            for _ in range(3):
                if self._u_set_gif_param(gif_idx, n, delay_ms, flag=1):
                    started = True
                    break
                time.sleep(0.2)
            if not started:
                self.close()
                raise RuntimeError("K95 Display hat Start-Befehl (0x0D) nicht bestätigt – bitte prüfen, ob der Schalter auf USB steht.")
            time.sleep(0.12)
            ok = True
            for i, raw in enumerate(frames_raw):
                if not self._u_send_screen_frame(i, raw):
                    ok = False
                    break
            time.sleep(0.05)
            self._u_set_gif_param(gif_idx, n, delay_ms, flag=0 if ok else 2)
            if not ok:
                self.close()
                self.full_upload_frame0 = None
                self.full_upload_seq += 1
                raise RuntimeError("Display-Frame-Übertragung unterbrochen.")
            # Lets the live engine know what frame 0 now holds (for sector diffing).
            self.full_upload_frame0 = frames_raw[0]
            self.full_upload_seq += 1
            return True

        with self._lock:
            return self._with_retry(_do_upload, prefer="wired")

    def sync_screen_time_stats(self, cpu_pct: int = 0, ram_pct: int = 0, vol_pct: int = 50):
        """Sync clock, date, CPU, RAM, volume (cmd 0x0B, works on BOTH Wired and 2.4GHz!)."""
        now = datetime.datetime.now()
        dow = (now.weekday() + 1) % 7
        payload = struct.pack(
            "<BBBHBBBBBB3x",
            max(0, min(100, int(vol_pct))),
            max(0, min(100, int(cpu_pct))),
            max(0, min(100, int(ram_pct))),
            now.year, now.month, now.day, now.hour, now.minute, now.second, dow,
        )
        with self._lock:
            if self.transport == "wireless":
                self._w_write(0x0B, 0, payload)
            else:
                self._u_write(0x0B, 0, payload)
