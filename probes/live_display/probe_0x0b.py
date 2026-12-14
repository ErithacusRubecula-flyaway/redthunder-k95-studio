"""0x0B-Test: schickt alle 2 s Probewerte (nur bekannter, sicherer Befehl).
CPU wandert 10 -> 30 -> 50 -> 70 -> 90, RAM fest 33, Lautstaerke fest 55.
Bytes 11-13 bleiben 0 (unveraendert wie bisher)."""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core

DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 240
k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
cpus = [10, 30, 50, 70, 90]
t0 = time.time()
i = 0
while time.time() - t0 < DURATION:
    cpu = cpus[i % len(cpus)]
    k._with_retry(lambda: k.sync_screen_time_stats(cpu_pct=cpu, ram_pct=33, vol_pct=55), prefer="wired")
    print(f"{int(time.time()-t0):4d}s  CPU={cpu}  RAM=33  VOL=55", flush=True)
    i += 1
    time.sleep(2)
k.close()
print("fertig", flush=True)
