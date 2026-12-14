"""
100% READ-ONLY probe & backup for RedThunder K95 (VID 0x258A, PID 0x019D).
Uses CDevG5KB (Fw=26) 520-byte HID Feature Reports (Report ID 0x09) on UsagePage 0xFF02, Usage 0x0002.
Writes NOTHING to keyboard flash or volatile state.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import time

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32

VID = 0x258A
PID_WIRED = 0x019D
REPORT_ID = 0x09
REPORT_LEN = 520  # 0x208 = 8-byte header + 512-byte payload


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


def open_k95_wired():
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    hDevInfo = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
    idx = 0
    found = None
    try:
        while True:
            did = SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(did)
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
            if "vid_258a&pid_019d" not in path.lower():
                continue
            kernel32.CreateFileW.restype = ctypes.c_void_p
            h = kernel32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
            if h in (-1, 0xFFFFFFFFFFFFFFFF, None):
                continue
            attrs = HIDD_ATTRIBUTES(Size=ctypes.sizeof(HIDD_ATTRIBUTES))
            hid.HidD_GetAttributes(ctypes.c_void_p(h), ctypes.byref(attrs))
            ppd = ctypes.c_void_p()
            caps = HIDP_CAPS()
            if hid.HidD_GetPreparsedData(ctypes.c_void_p(h), ctypes.byref(ppd)):
                hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(ppd)
            if caps.UsagePage == 0xFF02 and caps.Usage == 0x0002 and caps.FeatureReportByteLength == 520:
                found = (h, attrs.VersionNumber, path)
                break
            kernel32.CloseHandle(ctypes.c_void_p(h))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(hDevInfo))
    return found


def read_data(h, cmd, param, total_len, delay_ms=25):
    assert cmd & 0x80, "READ-ONLY GUARD: cmd must have bit 7 (0x80) set!"
    total_pkts = (total_len + 511) // 512
    out = bytearray()
    for pkt_idx in range(total_pkts):
        chunk = min(512, total_len - pkt_idx * 512)
        buf = (ctypes.c_ubyte * REPORT_LEN)()
        buf[0] = REPORT_ID
        buf[1] = cmd
        buf[2] = param
        buf[3] = 0
        buf[4] = total_pkts
        buf[5] = pkt_idx
        buf[6] = chunk & 0xFF
        buf[7] = (chunk >> 8) & 0xFF
        time.sleep(delay_ms / 1000.0)
        ok = hid.HidD_SetFeature(ctypes.c_void_p(h), buf, REPORT_LEN)
        if not ok:
            raise OSError(f"SetFeature failed (cmd=0x{cmd:02X}, err={kernel32.GetLastError()})")
        time.sleep(delay_ms / 1000.0)
        rbuf = (ctypes.c_ubyte * REPORT_LEN)()
        rbuf[0] = REPORT_ID
        ok = hid.HidD_GetFeature(ctypes.c_void_p(h), rbuf, REPORT_LEN)
        if not ok:
            raise OSError(f"GetFeature failed (cmd=0x{cmd:02X}, err={kernel32.GetLastError()})")
        out.extend(bytes(rbuf[8 : 8 + chunk]))
    return bytes(out)


def main():
    res = open_k95_wired()
    if not res:
        print("ERROR: RedThunder K95 wired (VID 258A PID 019D UP FF02) not found!")
        return
    h, fw_ver, path = res
    print(f"CONNECTED: RedThunder K95 Wired | FW=0x{fw_ver:04X} | {path}")
    try:
        pwd = read_data(h, 0x82, 1, 6)
        print(f"Password/ID (0x82): {pwd.hex(' ')}")

        led_cfg = read_data(h, 0x84, 0, 128)
        magic = led_cfg[0x7E:0x80].hex().upper()
        print(f"LED Cfg (0x84, 128B): magic={magic} (expected 5AA5)")
        print(f"  is_custom={led_cfg[9]}, hw_mode={led_cfg[10]}, gaoshou_grp={led_cfg[11]}")
        print(f"  sleep={led_cfg[0x16]}, debounce={led_cfg[0x18]}")
        print(f"  raw[0..32]: {led_cfg[:32].hex(' ')}")
        print(f"  modes[0x3A..0x60]: {led_cfg[0x3A:0x60].hex(' ')}")

        rgb_tab = read_data(h, 0x8A, 0, 512)
        print(f"RGB Table (0x8A, 512B): tail={rgb_tab[510:512].hex().upper()} | first 21B={rgb_tab[:21].hex(' ')}")

        game_rgb = read_data(h, 0x86, 0, 378)
        print(f"Custom Per-Key RGB (0x86, 378B): non-zero bytes={sum(1 for b in game_rgb if b != 0)}")

        # Save backup!
        backup_dir = r"C:\Users\felix\Documents\antigravity\charming-hypatia\k95-studio\backups"
        os.makedirs(backup_dir, exist_ok=True)
        backup_path = os.path.join(backup_dir, "k95_initial_backup.json")
        with open(backup_path, "w", encoding="utf-8") as f:
            json.dump({
                "fw_version": f"0x{fw_ver:04X}",
                "password_hex": pwd.hex(),
                "led_cfg_hex": led_cfg.hex(),
                "rgb_tab_hex": rgb_tab.hex(),
                "game_rgb_hex": game_rgb.hex(),
            }, f, indent=2)
        print(f"BACKUP SAVED: {backup_path}")
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(h))


if __name__ == "__main__":
    main()
