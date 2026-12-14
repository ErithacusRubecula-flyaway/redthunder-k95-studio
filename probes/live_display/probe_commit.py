"""Pakete 0..7 (ein 4-KB-Block) blau per 0x0C ohne Start, dann NUR 0x0D Commit (flag=0, gif 0, 1 Frame, 120 ms)."""
import ctypes, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core, hid

BLUE = bytes([0x00, 0x1F]) * 256

k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    print("Start in 10 s ...", flush=True)
    time.sleep(10)
    for pkt in range(8):
        buf = (ctypes.c_ubyte * 520)()
        buf[0], buf[1], buf[3], buf[4], buf[7] = 0x09, 0x0C, 0, pkt, 0x02
        for i, b in enumerate(BLUE):
            buf[8 + i] = b
        ok = hid.HidD_SetFeature(ctypes.c_void_p(k._handle), buf, 520)
        ack = k._u_read_input_ack(timeout_ms=2000)
        print(f"Paket {pkt}: send={bool(ok)} ack={ack.hex(' ') if ack else None}", flush=True)
    time.sleep(0.05)
    t0 = time.time()
    with k._lock:
        ok = k._u_set_gif_param(gif_idx=0, frame_num=1, delay_ms=120, flag=0)
    print(f"Commit 0x0D flag=0: ack={ok} {int((time.time()-t0)*1000)} ms", flush=True)
    time.sleep(0.5)
finally:
    k.close()
