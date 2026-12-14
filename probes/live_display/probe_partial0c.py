"""Teil-Update: einige 0x0C-Pakete von Frame 0 OHNE vorheriges 0x0D (kein Start, kein Commit).

Pakete 60..63 (= Bildzeilen ~64..68, Bildmitte) werden knallrot. Je Paket genau ein Versuch.
Nur 0x0C. Kein 0x0D, kein Reset, kein Flash-Befehl.
"""
import ctypes, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core, hid

RED = bytes([0xF8, 0x00]) * 256  # RGB565 BE, 512 B

k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    print("Start in 10 s ...", flush=True)
    time.sleep(10)
    for pkt in range(60, 64):
        buf = (ctypes.c_ubyte * 520)()
        buf[0], buf[1], buf[2], buf[3], buf[4], buf[5] = 0x09, 0x0C, 0x00, 0, pkt, 0x00
        buf[6], buf[7] = 0x00, 0x02
        for i, b in enumerate(RED):
            buf[8 + i] = b
        t0 = time.time()
        ok = hid.HidD_SetFeature(ctypes.c_void_p(k._handle), buf, 520)
        ack = k._u_read_input_ack(timeout_ms=2000)
        print(f"Paket {pkt}: send={bool(ok)} ack={ack.hex(' ') if ack else None} {int((time.time()-t0)*1000)} ms", flush=True)
        time.sleep(0.05)
    print("fertig", flush=True)
finally:
    k.close()
