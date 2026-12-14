"""ODM-Befehl 52 (SET_TEMPORARY_COMMAND_DATA) an das K95-Displaymodul.

Weg wie beim YD-Y65S (gleiche USB-ID 258a:019d): 520-B-Feature-Report 9, Byte 1 = Record 0x0C,
ab Byte 2 der ODM-Kopf  AA 34 18 00 00 00 01 00  + 24 B Inhalt.
Es werden NUR ODM-52-Pakete gebaut. Kein Reset, kein Flash-Befehl, kein 0x0D.

  python probe_odm52.py time 11 11        -> Bildschirmuhr auf 11:11 (Test, ob das Modul ODM-52 annimmt)
  python probe_odm52.py sys 60            -> Systeminfo 60 s lang alle 2 s (Probewerte)
  python probe_odm52.py resync            -> echte Uhrzeit wieder per 0x0B setzen
"""
import ctypes, datetime, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from k95_core import K95Core, hid

ODM_HDR = bytes([0xAA, 0x34, 0x18, 0x00, 0x00, 0x00, 0x01, 0x00])  # cmd 52, contentSize 24, isLast=1


def send_odm52(k: K95Core, content: bytes):
    assert len(content) <= 24
    buf = (ctypes.c_ubyte * 520)()
    buf[0] = 0x09
    buf[1] = 0x0C
    pkt = ODM_HDR + content.ljust(24, b"\x00")
    for i, b in enumerate(pkt):
        buf[2 + i] = b
    if not hid.HidD_SetFeature(ctypes.c_void_p(k._handle), buf, 520):
        raise OSError("SetFeature fehlgeschlagen")
    ack = k._u_read_input_ack(timeout_ms=800)
    return ack.hex(" ") if ack else None


def hu(dt: datetime.datetime) -> bytes:
    wd = (dt.weekday() + 1) % 7  # Sonntag = 0
    return bytes([0x5A, 0x01, 0x5A, dt.year % 100, dt.month, dt.day, dt.hour, dt.minute, dt.second, wd])


def wu(cpu, cpu_t, gpu, gpu_t, cur_t, max_t, min_t, weather, hum) -> bytes:
    y = bytearray(24)
    y[6] = 0x5A
    y[12] = cpu
    y[13] = cpu_t & 0xFF
    y[14] = gpu
    y[15] = gpu_t & 0xFF
    y[16] = cur_t & 0xFF
    y[17] = max_t & 0xFF
    y[18] = min_t & 0xFF
    y[19] = weather
    y[20] = hum
    return bytes(y)


def main():
    mode = sys.argv[1]
    k = K95Core()
    print("verbunden:", k.connect(prefer="wired"), flush=True)
    try:
        if mode == "time":
            h, m = int(sys.argv[2]), int(sys.argv[3])
            dt = datetime.datetime.now().replace(hour=h, minute=m, second=0)
            print("sende ODM-Uhr", dt.strftime("%H:%M"), "ack:", send_odm52(k, hu(dt)), flush=True)
        elif mode == "sys":
            dur = int(sys.argv[2]) if len(sys.argv) > 2 else 60
            cpus = [11, 33, 55, 77, 99]
            t0, i = time.time(), 0
            while time.time() - t0 < dur:
                c = cpus[i % len(cpus)]
                # CPU wechselt; GPU 44 %, CPU-Temp 66 °C, GPU-Temp 55 °C, Wetter 1, Temp 21/25/12 °C, Feuchte 50 %
                ack = send_odm52(k, wu(c, 66, 44, 55, 21, 25, 12, 1, 50))
                print(f"{int(time.time()-t0):4d}s CPU={c} ack={ack}", flush=True)
                i += 1
                time.sleep(2)
        elif mode == "resync":
            k.sync_screen_time_stats(cpu_pct=0, ram_pct=0, vol_pct=50)
            print("echte Uhrzeit per 0x0B gesetzt", flush=True)
    finally:
        k.close()


if __name__ == "__main__":
    main()
