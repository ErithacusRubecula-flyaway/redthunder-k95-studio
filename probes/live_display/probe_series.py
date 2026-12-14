"""Testreihe stilles Update.
A) 3x: Block 1 (Pakete 8..15) in Rot / Gruen / Gelb, dann Commit, 4 s warten.
B) 3x: nur Commit ohne Daten, 3 s warten.
Misst Zeiten je Paket und je Commit. Nur 0x0C und 0x0D flag=0.
"""
import ctypes, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core, hid

COLORS = [("Rot", 0xF800), ("Gruen", 0x07E0), ("Gelb", 0xFFE0)]


def send_pkt(k, pkt, color):
    data = bytes([color >> 8, color & 0xFF]) * 256
    buf = (ctypes.c_ubyte * 520)()
    buf[0], buf[1], buf[3], buf[4], buf[7] = 0x09, 0x0C, 0, pkt, 0x02
    for i, b in enumerate(data):
        buf[8 + i] = b
    t0 = time.perf_counter()
    hid.HidD_SetFeature(ctypes.c_void_p(k._handle), buf, 520)
    ack = k._u_read_input_ack(timeout_ms=2000)
    return (time.perf_counter() - t0) * 1000, ack


def commit(k):
    t0 = time.perf_counter()
    with k._lock:
        ok = k._u_set_gif_param(gif_idx=0, frame_num=1, delay_ms=120, flag=0)
    return (time.perf_counter() - t0) * 1000, ok


k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    print("Start in 10 s ...", flush=True)
    time.sleep(10)
    for name, col in COLORS:
        times = []
        for pkt in range(8, 16):
            ms, ack = send_pkt(k, pkt, col)
            times.append(f"{pkt}:{ms:.0f}ms/{ack.hex()[6:10] if ack else 'None'}")
        time.sleep(0.05)
        cms, ok = commit(k)
        print(f"A {name:5s} pakete {' '.join(times)} | commit {cms:.0f} ms ok={ok}", flush=True)
        time.sleep(4)
    for i in range(3):
        cms, ok = commit(k)
        print(f"B nur Commit #{i+1}: {cms:.0f} ms ok={ok}", flush=True)
        time.sleep(3)
finally:
    k.close()
