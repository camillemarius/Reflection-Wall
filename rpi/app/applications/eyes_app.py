# applications/eyes_app.py
# AUGEN: die Wand bekommt ein Gesicht und reagiert auf den Raum.
#   niemand da (Radar)     -> sie schlaeft: Augen zu, Z steigen auf, die Anzeige wird dunkel
#   jemand kommt           -> sie wacht auf, blinzelt und schaut sich um
#   ruhig                  -> die Pupillen wandern, sie blinzelt, manchmal zwinkert sie
#   ein Knall, Klatschen   -> sie erschrickt (weit offene Augen, kleine Pupillen)
#   Musik                  -> glueckliche Augen (^ ^), die im Takt wippen
#   lange passiert nichts  -> die Lider werden schwer
#   BT5                    -> sie zwinkert; BT4 fuehrt ins Menue
# Ohne Mikrofon reagiert sie nur auf Radar und Tasten, ohne Radar (PC) gilt jemand als da.
import logging
import random
import time
from typing import Callable

from app.driver.display.ascii_map import ASCII_16SEG
from app.driver.display.segments import (
    A, B, C, COLS, D1, D2, DPB, E, F, G1, G2, H, I, J, K, L, M, new_buffer,
)
from app.driver.display.text_layout import ROWS
from app.ui.app_host import StopApp
from app.ui.buttons import BT5

log = logging.getLogger(__name__)

FPS = 20
EYES = (2, 15)               # linke Spalte jedes Auges (6 Stellen breit)
PUPIL = B | C | E | F | G1 | G2 | H | I | J | K | L | M  # dichter Block
SMALL = G1 | G2 | I | L      # kleine Pupille (erschrocken)
SLASH, BACKSLASH = K | J, H | M
SLEEP_AFTER_S = 20.0         # so lange niemand da, bis sie einschlaeft
BORED_AFTER_S = 60.0         # so lange nichts los, bis die Lider schwer werden
STARTLE_DB = 18.0            # so viel lauter als die Ruhe: Schreck
STARTLE_S = 1.2
NOISE_DB = 8.0               # so viel lauter als die Ruhe: es ist etwas los (nicht langweilig)
WAKE_S = 1.5
WINK_S = 0.6
BLINK_S = 0.15
DIM, BRIGHT = 3, 15


def _default_sense():
    from app.driver.audio.beat import BeatListener
    return BeatListener()


def _put(b, row, col, mask):
    if 0 <= row < ROWS and 0 <= col < COLS:
        b[row * COLS + col] |= mask


def _outline(b, c0, top=0):
    """Ovales Auge in den Spalten c0..c0+5; top=1: das obere Lid haengt eine Zeile tiefer."""
    _put(b, top, c0, SLASH)
    _put(b, top, c0 + 5, BACKSLASH)
    for c in range(c0 + 1, c0 + 5):
        _put(b, top, c, A)
        _put(b, 3, c, D1 | D2)
    for r in range(top + 1, 3):
        _put(b, r, c0, E | F)
        _put(b, r, c0 + 5, B | C)
    _put(b, 3, c0, BACKSLASH)
    _put(b, 3, c0 + 5, SLASH)


def open_eye(b, c0, px, top=0, small=False):
    """Offenes Auge; px = Lage der Pupille 0 (links) .. 2 (rechts), die Pupille ist 2 breit."""
    _outline(b, c0, top)
    if small:  # erschrocken: kleine Pupille in der Mitte
        _put(b, 1 + top, c0 + 2, G2 | M)
        _put(b, 1 + top, c0 + 3, G1 | K)
        return
    col = c0 + 1 + max(0, min(2, px))
    for r in ((2,) if top else (1, 2)):
        _put(b, r, col, PUPIL)
        _put(b, r, col + 1, PUPIL)
    _put(b, 2 if top else 1, col + 1, DPB)     # Lichtpunkt


def closed_eye(b, c0):
    """Zu, als laechelnder Bogen."""
    _put(b, 1, c0, BACKSLASH)
    for c in range(c0 + 1, c0 + 5):
        _put(b, 2, c, A)
    _put(b, 1, c0 + 5, SLASH)


def happy_eye(b, c0, up=0):
    """Gluecklicher Bogen; up=1 hebt das Auge eine Zeile (Wippen im Takt)."""
    _put(b, 2 - up, c0, SLASH)
    _put(b, 1 - up, c0 + 1, SLASH)
    _put(b, 1 - up, c0 + 2, A)
    _put(b, 1 - up, c0 + 3, A)
    _put(b, 1 - up, c0 + 4, BACKSLASH)
    _put(b, 2 - up, c0 + 5, BACKSLASH)


def face(kind: str, px: int = 1, phase: float = 0.0, z: int = 0) -> list:
    """Ein ganzes Bild: kind = offen, blinzeln, zu, schlaf, schreck, gluecklich, zwinkern, muede."""
    b = new_buffer()
    for i, c0 in enumerate(EYES):
        if kind == "offen":
            open_eye(b, c0, px)
        elif kind == "muede":
            open_eye(b, c0, px, top=1)
        elif kind == "schreck":
            open_eye(b, c0, 1, small=True)
        elif kind == "gluecklich":
            happy_eye(b, c0, 1 if phase < 0.5 else 0)
        elif kind == "zwinkern" and i == 1:
            closed_eye(b, c0)
        elif kind == "zwinkern":
            open_eye(b, c0, px)
        else:  # blinzeln, zu, schlaf
            closed_eye(b, c0)
    if kind == "schlaf":  # Z steigen rechts auf, oben kleiner
        for k in range(2):
            row = 3 - ((z + 2 * k) % 4)
            _put(b, row, 22 + k, ASCII_16SEG["Z"])
    return b


class EyesApp:
    name = "AUGEN"
    hint = "BT5 ZWINKERN"

    def __init__(self, sense_factory=_default_sense, free_mic=None,
                 clock: Callable[[], float] = time.monotonic, rng=None, fps: int = FPS) -> None:
        self._sense_factory = sense_factory
        self._free_mic = free_mic
        self._clock = clock
        self._rng = rng or random.Random()
        self._frame_s = 1.0 / fps

    def _open_sense(self, ctx):
        if self._sense_factory is None:
            return None
        try:
            if self._free_mic is not None:
                ctx.run_blocking(self._free_mic)
            sense = self._sense_factory()
            sense.start()
            return sense
        except StopApp:
            raise
        except Exception:
            log.exception("Mikrofon fuer AUGEN nicht verfuegbar; sie reagiert nur auf Radar und Tasten")
            return None

    def run(self, ctx) -> None:
        sense = self._open_sense(ctx)
        set_levels = getattr(ctx.display, "set_levels", None)
        self._levels = None
        try:
            self._loop(ctx, sense, set_levels)
        finally:
            if sense is not None:
                sense.close()
            if set_levels and self._levels != BRIGHT:
                set_levels((BRIGHT,) * 12)

    def _bright(self, set_levels, level: int) -> None:
        if set_levels and self._levels != level:
            set_levels((level,) * 12)
            self._levels = level

    def _loop(self, ctx, sense, set_levels) -> None:
        rng, now = self._rng, self._clock()
        mode, since = "wach", now - WAKE_S          # wach, schlaf, aufwachen
        absent_since = None
        last_event = now
        px, target, next_look = 1.0, 1.0, now + 1.0
        next_blink = now + rng.uniform(2.0, 5.0)
        startle_until = wink_until = 0.0
        shown = None
        while True:
            now = self._clock()
            present = ctx.activity.person_present()
            present = True if present is None else present
            state = level = None
            if sense is not None:
                state = sense.state(now)
                level = sense.level_now()

            # Wer ist da?
            if present:
                absent_since = None
                if mode == "schlaf":
                    mode, since, last_event = "aufwachen", now, now
                    log.info("AUGEN: jemand ist da, sie wacht auf")
            else:
                absent_since = absent_since if absent_since is not None else now
                if mode != "schlaf" and now - absent_since >= SLEEP_AFTER_S:
                    mode, since = "schlaf", now
                    log.info("AUGEN: niemand da, sie schlaeft ein")

            # Was ist zu hoeren?
            if state is not None and level is not None:
                if level >= state.floor_db + STARTLE_DB and now >= startle_until:
                    startle_until, last_event = now + STARTLE_S, now
                    if mode == "schlaf":
                        mode, since = "aufwachen", now  # ein Knall weckt sie
                    log.info("AUGEN: Schreck (%.0f dB, Ruhe %.0f dB)", level, state.floor_db)
                elif level >= state.floor_db + NOISE_DB or state.music:
                    last_event = now
            if mode == "aufwachen" and now - since >= WAKE_S:
                mode = "wach"

            # Wohin schauen, wann blinzeln?
            if now >= next_look:
                target = rng.choice((0, 1, 1, 2))
                next_look = now + rng.uniform(1.5, 4.0)
            px += max(-0.2, min(0.2, target - px))
            blinking = now >= next_blink
            if now >= next_blink + BLINK_S:
                next_blink = now + rng.uniform(2.5, 7.0)
                if rng.random() < 0.15:
                    wink_until = now + WINK_S

            # Bild waehlen
            pos = int(round(px))
            if mode == "schlaf":
                frame = face("schlaf", z=int((now - since) * 1.5))
                self._bright(set_levels, DIM)
            else:
                self._bright(set_levels, BRIGHT)
                if now < startle_until:
                    frame = face("schreck")
                elif mode == "aufwachen":
                    t = now - since  # verschlafen: auf, zu, auf
                    frame = face("muede" if t < 0.5 else "zu" if t < 0.7 else "offen", pos)
                elif state is not None and state.music:
                    frame = face("gluecklich", phase=state.phase)
                elif now < wink_until:
                    frame = face("zwinkern", pos)
                elif blinking:
                    frame = face("blinzeln")
                elif now - last_event >= BORED_AFTER_S:
                    frame = face("muede", pos)
                else:
                    frame = face("offen", pos)
            if frame != shown:
                ctx.display.show_cells(frame)
                shown = frame
            if ctx.wait_button(timeout=self._frame_s) == BT5:
                wink_until, last_event = self._clock() + WINK_S, self._clock()
                if mode == "schlaf":
                    mode, since = "aufwachen", self._clock()
