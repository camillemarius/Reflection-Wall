# applications/tuner_app.py
# STIMMGERAET: zeigt den gespielten oder gesungenen Ton. Zeile 1: Note mit Oktave (deutsche
# Namen: CIS statt C#, H statt B) und Frequenz. Zeile 2: Abweichung in Cent, STIMMT ab 3 Cent.
# Zeilen 3 und 4: Zeiger von -50 (links) bis +50 Cent (rechts), die Mitte ist markiert.
# Nach dem Ende eines Tons bleibt die Anzeige kurz stehen. BT4 fuehrt ins Menue.
import statistics
import time
from collections import deque
from typing import Callable

from app.applications.pegel_app import _default_mic, open_mic
from app.driver.audio.pitch import detect, note_of
from app.driver.display.segments import COLS, D1, D2, VD, VU, center, new_buffer, put_line

FPS = 20
LANES = COLS * 3 - 1      # 71 senkrechte Spuren, die mittlere (35) ist 0 Cent
MID = LANES // 2
IN_TUNE_CENTS = 3.0
HOLD_S = 1.5              # so lange bleibt die letzte Note nach dem Ende des Tons stehen
SMOOTH = 5                # Median der letzten Messungen derselben Note


def _lane(buf, lane: int, rows) -> None:
    col, part = divmod(lane, 3)
    for row in rows:
        buf[row * COLS + col] |= VU[part] | VD[part]


def tuner_frame(name: str, octave: int, freq: float, cents: float) -> list:
    buf = new_buffer()
    put_line(buf, 0, center(f"{name}{octave}  {freq:.1f} HZ"))
    if abs(cents) <= IN_TUNE_CENTS:
        put_line(buf, 1, center("STIMMT"))
    else:
        word = "ZU HOCH" if cents > 0 else "ZU TIEF"
        put_line(buf, 1, center(f"{word} {cents:+.0f} CENT"))
    for col in range(COLS):
        buf[3 * COLS + col] |= D1 | D2           # Skala unten
    _lane(buf, MID, [3])                         # Marke fuer 0 Cent
    lane = MID + round(max(-50.0, min(50.0, cents)) * MID / 50)
    lanes = (MID - 1, MID, MID + 1) if abs(cents) <= IN_TUNE_CENTS else (lane,)
    for one in lanes:
        _lane(buf, one, [2, 3])
    return buf


def idle_frame() -> list:
    buf = new_buffer()
    put_line(buf, 1, center("SPIEL EINEN TON"))
    return buf


class TunerApp:
    name = "STIMMGERAET"
    hint = "TON SPIELEN"

    def __init__(self, mic_factory=_default_mic, free_mic=None,
                 clock: Callable[[], float] = time.monotonic, fps: int = FPS) -> None:
        self._mic_factory = mic_factory
        self._free_mic = free_mic
        self._clock = clock
        self._frame_s = 1.0 / fps

    def run(self, ctx) -> None:
        mic = open_mic(ctx, self._mic_factory, self._free_mic)
        try:
            self._loop(ctx, mic)
        finally:
            mic.close()

    def _loop(self, ctx, mic) -> None:
        history = deque(maxlen=SMOOTH)   # (Note als Halbtonzahl, Frequenz)
        last_seen = None
        shown = None
        while True:
            now = self._clock()
            freq = detect(mic.latest())
            if freq is not None:
                name, octave, cents = note_of(freq)
                key = (name, octave)
                if history and history[-1][0] != key:
                    history.clear()
                history.append((key, freq))
                last_seen = now
                ctx.activity.touch()  # wer stimmt, ist da: kein automatisches Aus
            if last_seen is not None and now - last_seen <= HOLD_S and history:
                smooth = statistics.median(f for _, f in history)
                name, octave, cents = note_of(smooth)
                frame = tuner_frame(name, octave, smooth, cents)
            else:
                history.clear()
                frame = idle_frame()
            if frame != shown:
                ctx.display.show_cells(frame)
                shown = frame
            ctx.wait_button(timeout=self._frame_s)
