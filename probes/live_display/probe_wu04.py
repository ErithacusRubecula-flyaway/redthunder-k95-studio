"""Systeminfo-Paket (ODM Wu) einmalig ueber Record 0x04 (Modul-cmd 0x52), mit Sicherung + Wiederherstellung.

Ablauf: LED-Profil lesen + sichern -> Wu (CPU 77) -> 10 s -> Wu (CPU 33) -> 10 s -> Profil zurueck.
Nur 0x84 (lesen) und 0x04 (schreiben). Kein Reset, kein Flash-Befehl.
"""
import pathlib, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core

HERE = pathlib.Path(__file__).parent
BACKUP = HERE / "led_cfg_backup.bin"


def wu_window(cpu):
    y = bytearray(128)
    y[6] = 0x5A
    y[12], y[13], y[14], y[15] = cpu, 66, 44, 55      # CPU %, CPU-Temp, GPU %, GPU-Temp
    y[16], y[17], y[18], y[19], y[20] = 21, 25, 12, 1, 50
    y[0x7E], y[0x7F] = 0x5A, 0xA5                      # Profil-Marker behalten
    return bytes(y)


k = K95Core()
print("verbunden:", k.connect(prefer="wired"), flush=True)
try:
    cfg = k.read_led_cfg()
    BACKUP.write_bytes(bytes(cfg))
    print("Sicherung:", BACKUP, flush=True)
    print(bytes(cfg).hex(" "), flush=True)
    for cpu in (77, 33):
        time.sleep(0.05)
        with k._lock:
            k._u_write(0x04, 0, wu_window(cpu))
        ack = k._u_read_input_ack(timeout_ms=800)
        print(f"Wu CPU={cpu} gesendet, ack:", ack.hex(" ") if ack else None, flush=True)
        time.sleep(10)
finally:
    time.sleep(0.05)
    k.write_led_cfg(bytes(cfg))
    ack = k._u_read_input_ack(timeout_ms=800)
    print("LED-Profil zurueckgeschrieben, ack:", ack.hex(" ") if ack else None, flush=True)
    back = k.read_led_cfg()
    print("Profil identisch:", bytes(back) == bytes(cfg), flush=True)
    k.close()
