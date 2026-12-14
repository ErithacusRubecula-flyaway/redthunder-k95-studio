"""GIF-Slot: 1 Piep = 0x0D Commit (flag=0) mit gif_idx=1, 12 s; 2 Piep = Commit gif_idx=0 (zurueck)."""
import sys, time, winsound
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core

k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    time.sleep(8)
    for i, idx in enumerate((1, 0), 1):
        for _ in range(i):
            winsound.Beep(1000, 150); time.sleep(0.15)
        time.sleep(0.5)
        t0 = time.perf_counter()
        with k._lock:
            ok = k._u_set_gif_param(gif_idx=idx, frame_num=1, delay_ms=120, flag=0)
        print(f"Schritt {i}: Commit gif_idx={idx} ack={ok} {(time.perf_counter()-t0)*1000:.0f} ms", flush=True)
        time.sleep(12)
finally:
    k.close()
