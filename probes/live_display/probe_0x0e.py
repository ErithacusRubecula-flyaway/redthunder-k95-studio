"""0x0E (light bar music data) mit Nullen: kommt eine Bestaetigung? Zum Vergleich vorher 0x07 (bei FW 3003 ignoriert)."""
import ctypes, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core, hid

def raw(k, cmd, n):
    buf = (ctypes.c_ubyte * 520)()
    buf[0], buf[1], buf[4], buf[5] = 0x09, cmd, 1, 0
    buf[6], buf[7] = n & 0xFF, n >> 8
    ok = hid.HidD_SetFeature(ctypes.c_void_p(k._handle), buf, 520)
    t0 = time.perf_counter()
    ack = k._u_read_input_ack(timeout_ms=1500)
    return ok, ack, (time.perf_counter() - t0) * 1000

k = K95Core(); print("verbunden:", k.connect(prefer="wired"))
try:
    k._u_read_input_ack(timeout_ms=300)  # alte Antworten leeren
    for cmd in (0x0E, 0x0E):
        ok, ack, ms = raw(k, cmd, 64)
        print(f"cmd 0x{cmd:02X}: send={bool(ok)} ack={ack.hex(' ') if ack else None} {ms:.0f} ms")
        time.sleep(0.3)
finally:
    k.close()
