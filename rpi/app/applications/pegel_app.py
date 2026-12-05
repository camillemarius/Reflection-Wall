# applications/pegel_app.py
# Lautstaerke der Umgebung auf der Wand, wie die Balkenanzeigen an Partys. Das Mikrofon liefert
# laufend Ton, die FFT zerlegt ihn in Frequenzbaender (driver/audio/spectrum.py), jedes Band
# ist ein Balken. BT5 wechselt die Ansicht, BT4 fuehrt zurueck ins Menue.
#   SPEKTRUM  24 Baender, tief links, hoch rechts; je Spalte 12 Stufen (3 Striche je Zeile)
#   SPIEGEL   12 Baender, die Baesse in der Mitte, nach aussen hoeher
#   PEGEL     Gesamtlautstaerke als waagrechter Balken mit 72 Stufen (3 Striche je Stelle)
# Ein kleiner Strich ueber dem Balken zeigt die letzte Spitze. Lauter Ton zaehlt als Aktivitaet:
# solange es laut ist, schaltet die Wand nicht automatisch ab.
import logging
import time
from typing import Callable

from app.driver.audio.spectrum import BarMeter, Spectrum, rms_db
from app.driver.display.segments import COLS, VD, VU, center, hbar, new_buffer, put_line
from app.driver.display.text_layout import ROWS
from app.ui.buttons import BT5

log = logging.getLogger(__name__)

FPS = 30
LEVELS = ROWS * 3            # 12 waagrechte Ebenen
LANES = COLS * 3             # 72 senkrechte Spuren
MODES = ("SPEKTRUM", "SPIEGEL", "PEGEL")
TITLE_S = 0.8
ACTIVE_SHARE = 1 / 3         # ab diesem Anteil der vollen Hoehe zaehlt Ton als Aktivitaet
PREPARING = ["MIKROFON WIRD", "VORBEREITET"]


def _default_mic():
    from app.driver.audio.mic import MicRing
    return MicRing()


def open_mic(ctx, mic_factory, free_mic=None):
    """Mikrofon fuer eine Anwendung: CHAT gibt es vorher frei (free_mic). Fehlt es, zeigt die
    Wand KEIN MIKROFON, bis BT4 zurueckfuehrt."""
    if free_mic is not None:
        ctx.display.show_lines(PREPARING)
        ctx.run_blocking(free_mic)
    mic = mic_factory()
    try:
        mic.start()
    except Exception:
        log.exception("Mikrofon laesst sich nicht oeffnen")
        ctx.display.show_lines(["KEIN MIKROFON", "BT4 ZURUECK"])
        while True:
            ctx.wait_button()
    return mic


def draw_columns(heights, peaks) -> list:
    """Ein Balken je Spalte, von unten; Hoehe 0..12. Spitze als einzelner Strich darueber."""
    buf = new_buffer()
    for col, (height, peak) in enumerate(zip(heights, peaks)):
        if col >= COLS:
            break
        for step in range(min(height, LEVELS)):
            hbar(buf, col, LEVELS - 1 - step)
        if peak > height:
            hbar(buf, col, LEVELS - min(peak, LEVELS))
    return buf


def mirror_columns(values) -> list:
    """12 Werte auf 24 Spalten: Wert 0 in der Mitte (Spalten 11 und 12), nach aussen weiter."""
    half = COLS // 2
    out = [0] * COLS
    for i, value in enumerate(values[:half]):
        out[half - 1 - i] = value
        out[half + i] = value
    return out


def _lane(buf, lane: int) -> None:
    col, part = divmod(lane, 3)
    for row in range(ROWS):
        buf[row * COLS + col] |= VU[part] | VD[part]


def draw_level(level: int, peak: int) -> list:
    """Waagrechter Balken ueber alle vier Zeilen, 0..72 senkrechte Striche von links."""
    buf = new_buffer()
    for lane in range(min(level, LANES)):
        _lane(buf, lane)
    if peak > level:
        _lane(buf, min(peak, LANES) - 1)
    return buf


class PegelApp:
    name = "LAUTSTAERKE"
    hint = "BT5 ANSICHT"

    def __init__(self, mic_factory=_default_mic, free_mic=None,
                 clock: Callable[[], float] = time.monotonic, fps: int = FPS) -> None:
        self._mic_factory = mic_factory
        self._free_mic = free_mic  # CHAT haelt das Mikrofon offen: erst freigeben
        self._clock = clock
        self._frame_s = 1.0 / fps

    def run(self, ctx) -> None:
        mic = open_mic(ctx, self._mic_factory, self._free_mic)
        try:
            self._loop(ctx, mic)
        finally:
            mic.close()

    def _title(self, ctx, mode: str) -> None:
        buf = new_buffer()
        put_line(buf, 1, center(mode))
        ctx.display.show_cells(buf)
        if ctx.wait_button(timeout=TITLE_S) == BT5:
            raise _NextMode

    def _loop(self, ctx, mic) -> None:
        mode = 0
        while True:
            try:
                self._title(ctx, MODES[mode])
                self._show(ctx, mic, MODES[mode])
            except _NextMode:
                pass
            mode = (mode + 1) % len(MODES)

    def _show(self, ctx, mic, mode: str) -> None:
        if mode == "PEGEL":
            meter = BarMeter(1, steps=LANES, fall=1.2, peak_fall=0.5)
            spectrum = None
        else:
            bands = COLS if mode == "SPEKTRUM" else COLS // 2
            spectrum = Spectrum(bands)
            meter = BarMeter(bands, steps=LEVELS)
        next_frame = self._clock()
        while True:
            samples = mic.latest()
            if spectrum is None:
                heights, peaks = meter.update([rms_db(samples)])
                buf = draw_level(heights[0], peaks[0])
            else:
                heights, peaks = meter.update(spectrum.levels_db(samples))
                if mode == "SPIEGEL":
                    heights, peaks = mirror_columns(heights), mirror_columns(peaks)
                buf = draw_columns(heights, peaks)
            ctx.display.show_cells(buf)
            if max(heights) >= meter.steps * ACTIVE_SHARE:
                ctx.activity.touch()
            next_frame += self._frame_s
            wait = next_frame - self._clock()
            if wait < 0:  # zu langsam: nicht nachholen, sondern im Takt weiter
                next_frame = self._clock()
                wait = 0
            if ctx.wait_button(timeout=wait) == BT5:
                raise _NextMode


class _NextMode(Exception):
    pass
