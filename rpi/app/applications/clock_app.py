# applications/clock_app.py
# UHR: die Zeit in grossen Ziffern ueber alle vier Zeilen, aus Segmenten gebaut wie eine
# grosse Siebensegment-Anzeige (Owner 2026-12-05: "einfach die Zahl in gross ... ohne Datum").
# Der Doppelpunkt blinkt im Sekundentakt. BT5 wechselt zur Wortuhr (ES IST VIERTEL NACH DREI).
import datetime
from typing import Callable

from app.driver.display.segments import A, B, C, COLS, D1, D2, E, F, G1, G2, I, L, new_buffer
from app.driver.display.text_layout import CHARS_PER_ROW, wrap
from app.ui.buttons import BT5

# Ziffer: 2 Stellen breit, 4 Zeilen hoch (normale Proportionen; 4 breit war zu breit, 5.12.).
# a oben, b/c rechts, d unten, e/f links, g Mitte
DIGIT_SEGS = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
    "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg",
}
DIGIT_W = 2
DIGIT_COLS = (5, 8, 13, 16)   # vier Ziffern, mittig; der Doppelpunkt steht in Spalte 11
COLON_COL = 11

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


def _put(b, row, col, mask):
    if 0 <= row < 4 and 0 <= col < COLS:
        b[row * COLS + col] |= mask


def big_digit(b, x, ch):
    """Ziffer ch, fett (Owner 5.12.: "in bold"): die senkrechten Striche doppelt, die Mitte
    doppelt; oben und unten einfach, damit sich keine Linien kreuzen. Linke Kante in Spalte x."""
    segs = DIGIT_SEGS.get(ch, "")
    for col in range(x, x + DIGIT_W):
        if "a" in segs:
            _put(b, 0, col, A)                    # oben
        if "g" in segs:
            _put(b, 1, col, D1 | D2)              # Mitte: unten in Zeile 1 und oben in Zeile 2
            _put(b, 2, col, A)
        if "d" in segs:
            _put(b, 3, col, D1 | D2)              # unten
    for rows, left, right in (((0, 1), "f", "b"), ((2, 3), "e", "c")):
        for row in rows:
            if left in segs:
                _put(b, row, x, E | F | I | L)
            if right in segs:
                _put(b, row, x + DIGIT_W - 1, B | C | I | L)


def big_time(now: datetime.datetime, colon: bool = True) -> list:
    """HH:MM in riesigen Ziffern; eine fuehrende Null der Stunde bleibt leer."""
    b = new_buffer()
    text = f"{now.hour:2d}{now.minute:02d}"
    for x, ch in zip(DIGIT_COLS, text):
        big_digit(b, x, ch)
    if colon:  # zwei kleine Quadrate, ueber und unter der Mitte
        _put(b, 1, COLON_COL, G1 | G2 | E | C | D1 | D2)
        _put(b, 2, COLON_COL, A | F | B | G1 | G2)
    return b


class ClockApp:
    name = "UHR"
    hint = "BT5 IN WORTEN"

    def __init__(self, now: Callable[[], datetime.datetime] = datetime.datetime.now) -> None:
        self._now = now

    def run(self, ctx) -> None:
        shown = None
        in_words = False
        while True:
            now = self._now()
            if in_words:
                rows, _ = wrap(words(now))
                frame = ("lines", tuple(r.rstrip() for r in rows))
            else:
                frame = ("cells", tuple(big_time(now, colon=now.second % 2 == 0)))
            if frame != shown:
                if frame[0] == "lines":
                    ctx.display.show_lines(list(frame[1]))
                else:
                    ctx.display.show_cells(list(frame[1]))
                shown = frame
            if ctx.wait_button(timeout=0.25) == BT5:
                in_words = not in_words
