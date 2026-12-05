# link/time_sync.py
# Gibt dem ESP die genaue Zeit: TIME|<UTC-Sekunden>, sobald die Uhr des Pi ueber NTP gestellt
# ist. Der ESP stellt sich sonst nur ueber sein eigenes WLAN; scheitert das, laesst er den
# Nachtlauf aus (5.12.: seit dem 7.11. kein Abgleich, jede Nacht NoClock).
# Ein ESP mit aelterer Firmware antwortet ERROR|UNKNOWN; das ist harmlos.
import concurrent.futures
import logging
import os
import time
from typing import Callable

from app.link.pi_link import LinkBusy

log = logging.getLogger(__name__)

SYNC_FLAG = "/run/systemd/timesync/synchronized"  # legt systemd-timesyncd nach dem NTP-Abgleich an
WAIT_SYNC_S = 15.0       # so oft wird geschaut, ob die Uhr des Pi schon gestellt ist
GIVE_UP_S = 900.0        # laenger wird nicht gewartet
BUSY_RETRY_S = 0.5
ANSWER_WAIT_S = 5.0


def clock_synced() -> bool:
    return os.path.exists(SYNC_FLAG)


def send_time(link, stop, synced: Callable[[], bool] = clock_synced,
              now: Callable[[], float] = time.time,
              sleep: Callable[[float], None] = time.sleep,
              monotonic: Callable[[], float] = time.monotonic) -> str:
    """Schickt TIME einmal; gibt "ok", "alt" (ESP kennt TIME nicht), "fehler" oder "aus" zurueck."""
    start = monotonic()
    while not synced():
        if stop.is_set():
            return "aus"
        if monotonic() - start >= GIVE_UP_S:
            log.warning("Uhr des Pi nicht ueber NTP gestellt; der ESP bekommt keine Zeit")
            return "fehler"
        sleep(WAIT_SYNC_S)
    for _ in range(20):
        if stop.is_set():
            return "aus"
        try:
            future = link.request("TIME", str(int(now())))
        except LinkBusy:
            sleep(BUSY_RETRY_S)
            continue
        try:
            answer = future.result(timeout=ANSWER_WAIT_S)
        except concurrent.futures.TimeoutError:
            answer = None
        if answer is None:
            continue
        if answer.command == "OK":
            log.info("Genaue Zeit an den ESP gegeben")
            return "ok"
        if answer.command == "ERROR" and answer.data == "UNKNOWN":
            log.info("Der ESP kennt TIME noch nicht (Firmware vor 2026-12-05)")
            return "alt"
        log.warning("TIME mit %s %s beantwortet", answer.command, answer.data)
        return "fehler"
    return "fehler"
