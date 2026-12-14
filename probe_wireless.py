"""
100% READ-ONLY probe for RedThunder K95 over 2.4 GHz Wireless Dongle (VID 0x258A, PID 0x0150).
Protocol: CDev3632 (UP 0xFF02, U 0x0002, In=20, Out=20, Report ID 0x13, 14B/pkt, sum checksum).
"""
import ctypes
import ctypes.wintypes as wt
import time

setupapi = ctypes.windll.setupapi
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD), ("Reserved", ctypes.c_void_p)]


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


def open_dongle():
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    hDevInfo = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
    idx = 0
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
            if "vid_258a&pid_0150" not in path.lower():
                continue
            kernel32.CreateFileW.restype = ctypes.c_void_p
            h = kernel32.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)
            if h in (-1, 0xFFFFFFFFFFFFFFFF, None):
                continue
            ppd = ctypes.c_void_p()
            caps = HIDP_CAPS()
            if hid.HidD_GetPreparsedData(ctypes.c_void_p(h), ctypes.byref(ppd)):
                hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(ppd)
            if caps.UsagePage == 0xFF02 and caps.Usage == 0x0002 and caps.InputReportByteLength == 20 and caps.OutputReportByteLength == 20:
                return h, path
            kernel32.CloseHandle(ctypes.c_void_p(h))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(hDevInfo))
    return None


def write_pkt(h, pkt: bytes, timeout_ms=1000):
    evt = kernel32.CreateEventW(None, True, False, None)
    try:
        ov = OVERLAPPED(hEvent=evt)
        buf = (ctypes.c_ubyte * 20)(*pkt)
        nw = wt.DWORD(0)
        ok = kernel32.WriteFile(ctypes.c_void_p(h), buf, 20, ctypes.byref(nw), ctypes.byref(ov))
        if not ok:
            if kernel32.GetLastError() == 997:
                if kernel32.WaitForSingleObject(evt, timeout_ms) != 0:
                    kernel32.CancelIo(ctypes.c_void_p(h))
                    raise TimeoutError("WriteFile timeout")
                kernel32.GetOverlappedResult(ctypes.c_void_p(h), ctypes.byref(ov), ctypes.byref(nw), False)
            else:
                raise OSError(f"WriteFile err={kernel32.GetLastError()}")
    finally:
        kernel32.CloseHandle(evt)


def read_pkt(h, timeout_ms=2000):
    evt = kernel32.CreateEventW(None, True, False, None)
    try:
        ov = OVERLAPPED(hEvent=evt)
        buf = (ctypes.c_ubyte * 20)()
        nr = wt.DWORD(0)
        ok = kernel32.ReadFile(ctypes.c_void_p(h), buf, 20, ctypes.byref(nr), ctypes.byref(ov))
        if not ok:
            if kernel32.GetLastError() == 997:
                if kernel32.WaitForSingleObject(evt, timeout_ms) != 0:
                    kernel32.CancelIo(ctypes.c_void_p(h))
                    return None
                kernel32.GetOverlappedResult(ctypes.c_void_p(h), ctypes.byref(ov), ctypes.byref(nr), False)
            else:
                raise OSError(f"ReadFile err={kernel32.GetLastError()}")
        return bytes(buf[:20])
    finally:
        kernel32.CloseHandle(evt)


def make_pkt(cmd, total_pkts, pkt_idx, param, payload=b""):
    p = bytearray(20)
    p[0] = 0x13
    p[1] = cmd & 0xFF
    p[2] = total_pkts & 0xFF
    p[3] = pkt_idx & 0xFF
    p[4] = ((param & 0x0F) << 4) | (len(payload) & 0x0F)
    p[5 : 5 + len(payload)] = payload
    p[19] = sum(p[:19]) & 0xFF
    return bytes(p)


def read_cmd_wireless(h, cmd, param, total_len):
    """Read multi-packet response using CDev3632 SendCMD (cmd | 0x40)."""
    # Send read request packet
    req = make_pkt(cmd, 1, 0, param, b"")
    write_pkt(h, req)
    out = bytearray()
    total_pkts = (total_len + 13) // 14
    got = 0
    for _ in range(total_pkts + 10):
        resp = read_pkt(h, timeout_ms=1500)
        if not resp:
            break
        if resp[0] == 0x13 and resp[1] == cmd:
            csum = sum(resp[:19]) & 0xFF
            if csum != resp[19]:
                print(f"  WARN checksum mismatch: got {resp[19]:02x}, expected {csum:02x}")
            chunk_len = resp[4] & 0x0F
            out.extend(resp[5 : 5 + chunk_len])
            got += 1
            if len(out) >= total_len or got >= resp[2]:
                break
    return bytes(out[:total_len])


def main():
    res = open_dongle()
    if not res:
        print("ERROR: 2.4GHz Dongle (VID 258A PID 0150) not found!")
        return
    h, path = res
    print(f"CONNECTED 2.4GHz DONGLE: {path}")
    try:
        cfg = read_cmd_wireless(h, 0x44, 0, 128)
        print(f"GetLED (0x44) len={len(cfg)} | magic={cfg[0x7E:0x80].hex().upper() if len(cfg)>=128 else 'SHORT'}")
        if len(cfg) >= 128:
            print(f"  is_custom={cfg[9]}, hw_mode={cfg[10]}, gaoshou_grp={cfg[11]}, sleep={cfg[0x16]}, debounce={cfg[0x18]}")
            print(f"  raw[0..32]: {cfg[:32].hex(' ')}")
            print(f"  modes[0x3A..0x60]: {cfg[0x3A:0x60].hex(' ')}")
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(h))


if __name__ == "__main__":
    main()
