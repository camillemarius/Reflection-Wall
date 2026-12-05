# applications/clock_app.py
# UHR: die Zeit als Satz (Wortuhr), darunter Wochentag, Datum und die genaue Zeit.
#   ES IST VIERTEL NACH
#   DREI
#
#   SA 5.12.          15:16
import datetime
from typing import Callable

from app.driver.display.text_layout import CHARS_PER_ROW, wrap

HOURS = ("ZWOELF", "EINS", "ZWEI", "DREI", "VIER", "FUENF", "SECHS", "SIEBEN", "ACHT", "NEUN",
         "ZEHN", "ELF")
DAYS = ("MO", "DI", "MI", "DO", "FR", "SA", "SO")
# Je fuenf Minuten: (Satz, gilt fuer die naechste Stunde)
PHRASES = (
    ("{h} UHR", False), ("FUENF NACH {h}", False), ("ZEHN NACH {h}", False),
    ("VIERTEL NACH {h}", False), ("ZWANZIG NACH {h}", False), ("FUENF VOR HALB {h}", True),
    ("HALB {h}", True), ("FUENF NACH HALB {h}", True), ("ZWANZIG VOR {h}", True),
    ("VIERTEL VOR {h}", True), ("ZEHN VOR {h}", True), ("FUENF VOR {h}", True),
)


def words(now: datetime.datetime) -> str:
    """ES IST ... auf fuenf Minuten gerundet."""
    minutes = now.hour * 60 + now.minute + 2         # runden: 12:58 ist "ein Uhr"
    hour, five = divmod(minutes, 60)
    phrase, next_hour = PHRASES[five // 5]
    h = (hour + (1 if next_hour else 0)) % 12
    name = HOURS[h]
    if phrase == "{h} UHR" and h == 1:
        name = "EIN"
    return "ES IST " + phrase.format(h=name)


def clock_lines(now: datetime.datetime) -> list:
    rows, _ = wrap(words(now))
    top = [r.rstrip() for r in rows if r.strip()][:3]
    top += [""] * (3 - len(top))
    left = f"{DAYS[now.weekday()]} {now.day}.{now.month}."
    right = f"{now.hour:02d}:{now.minute:02d}"
    return top + [left + " " * max(1, CHARS_PER_ROW - len(left) - len(right) - 1) + right]


class ClockApp:
    name = "UHR"
    hint = ""   # keine Tasten ausser BT4

    def __init__(self, now: Callable[[], datetime.datetime] = datetime.datetime.now) -> None:
        self._now = now

    def run(self, ctx) -> None:
        shown = None
        while True:
            lines = clock_lines(self._now())
            if lines != shown:
                ctx.display.show_lines(lines)
                shown = lines
            ctx.wait_button(timeout=1.0)
