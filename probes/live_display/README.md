# Live-Display-Tests (2026-12-14)

Testskripte der Live-Display-Untersuchung. Ergebnisse: `PROTOCOL.md` §4.3–§5 und `HANDOFF_AND_LIVE_DISPLAY_RESEARCH.md` §3a.
Alle nur im USB-Kabelmodus. Kein Reset, kein Firmware-Flash.

| Skript | Was es tut | Ergebnis |
|---|---|---|
| `probe_0x0b.py [s]` | `0x0B` alle 2 s mit wechselnder CPU | nur die Uhr wird angezeigt |
| `probe_odm52.py time HH MM \| sys [s] \| resync` | ODM-Befehl 52 im `0x0C`-Block | Uhr friert ein (Menü GIF → Time löst es), Werte nicht übernommen |
| `probe_wu04.py` | ODM-Systeminfo als `0x04`-Fenster, mit Sicherung und Wiederherstellung des LED-Profils | nichts auf dem Display |
| `probe_partial0c.py` | 4 `0x0C`-Pakete ohne `0x0D`-Start | landen still im GIF, sichtbar erst nach Neuladen der Ansicht; Rest des 4-KB-Blocks wird weiß |
| `probe_commit.py` | 8 Pakete (ein Block) + nur `0x0D` Commit | **Anzeige lädt sofort neu, kein Ladebildschirm** |
| `probe_series.py` | 3 Farbwechsel + 3 Commits ohne Daten, mit Zeitmessung | zuverlässig; 72 ms/Paket, 91 ms/Commit, kein Flackern |

| `probe_0x0e.py` | `0x0E` mit Nullen | lokale „unbekannt“-Antwort wie `0x07`/`0x09` |
| `probe_0x0b_flicker.py` | `0x0B` Bytes 11–13 / param einzeln, mit Pieptönen | keine sichtbare Wirkung |
| `probe_gifidx.py` | Commit `gif_idx 1`, dann 0 | gleiches Bild; Commit schaltet auf GIF |

Die Teil-Update-Skripte überschreiben Teile von Frame 0 des gespeicherten GIFs.
