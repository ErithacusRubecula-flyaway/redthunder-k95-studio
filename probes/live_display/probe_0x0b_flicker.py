"""0x0B: jeweils EIN Wert geaendert, je Schritt genau EIN Senden, vorher n Pieptoene (n = Schrittnummer), 10 s Pause."""
import datetime, struct, sys, time, winsound
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core


def payload(b11=0, b12=0, b13=0):
    n = datetime.datetime.now()
    return struct.pack("<BBBHBBBBBBBBB", 55, 77, 33, n.year, n.month, n.day, n.hour, n.minute, n.second,
                       (n.weekday() + 1) % 7, b11, b12, b13)


STEPS = [
    ("normal (Vergleich)", 0, {}),
    ("Byte 11 = FF", 0, {"b11": 0xFF}),
    ("Byte 12 = FF", 0, {"b12": 0xFF}),
    ("Byte 13 = FF", 0, {"b13": 0xFF}),
    ("param = 1", 1, {}),
    ("param = 2", 2, {}),
    ("normal (Vergleich)", 0, {}),
]

k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    time.sleep(5)
    for i, (name, param, kw) in enumerate(STEPS, 1):
        for _ in range(i):
            winsound.Beep(1000, 150)
            time.sleep(0.15)
        time.sleep(0.5)
        with k._lock:
            k._u_write(0x0B, param, payload(**kw))
        ack = k._u_read_input_ack(timeout_ms=1500)
        print(f"Schritt {i}: {name} ack={ack.hex(' ') if ack else None}", flush=True)
        time.sleep(10)
finally:
    k.close()
