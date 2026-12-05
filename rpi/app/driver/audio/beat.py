# driver/audio/beat.py
# Takterkennung fuer TANZ 3D. Je Block (1024 Werte, 43 je Sekunde) misst feed(), wie stark der
# Klang neu einsetzt (spektraler Fluss: um wie viel die Frequenzen lauter geworden sind). Schlag-
# zeug und Bass ergeben so eine Kurve mit Spitzen auf den Schlaegen. state() sucht in den letzten
# acht Sekunden den Abstand, in dem sich die Spitzen wiederholen (Autokorrelation, 80 bis 160 BPM,
# Tempi nahe 116 bevorzugt), und mit einem Kamm, wann der letzte Schlag war.
import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import numpy as np

from app.driver.audio.spectrum import SAMPLE_RATE

BLOCK = 1024
_LAST_FLOOR = None     # Ruhe im Raum, ueber Starts der Anwendung hinweg (dB)
HISTORY_S = 6.0
BPM_MIN, BPM_MAX = 80.0, 160.0
PREFER_BPM = 116.0
# Musik ist, was ueber Sekunden dasselbe Tempo hat. An der Wand (2026-12-05) sprang die Klarheit
# bei Musik im Hintergrund zwischen 0.1 und 0.5, das Tempo blieb aber bei 118-119 BPM; im
# stillen Raum sprang das Tempo (86, 92, 100, 104, 115). Die Klarheit allein taugt darum nicht.
STEADY_S = 3.0         # so lange schaut die Erkennung zurueck
STEADY_TOL = 0.03      # gleiches Tempo: hoechstens 3 % vom Median
TRUST_TOL = 0.015      # nachgefuehrt wird nur mit Schaetzungen so nahe am ruhigen Tempo (echte
                       # Musik an der Wand: +-0.5 BPM; ein Ausreisser auf 123 BPM verschob sonst
                       # den Schlag um ein Fuenftel)
STEADY_ON = 0.6        # Anteil gleicher Schaetzungen, ab dem Musik gilt ...
STEADY_OFF = 0.35      # ... und unter dem sie endet
CLARITY_ON = 0.18      # mittlere Klarheit fuer den Start: echte Musik an der Wand ~0.25,
CLARITY_KEEP = 0.12    # Sprechen ~0.10, Rauschen ~0.05; zum Weitertanzen reicht weniger
QUIET_DB = 4.0         # die letzte halbe Sekunde hoechstens so viel ueber der Ruhe: still ...
QUIET_WINDOW_S = 0.5
PAUSE_S = 1.5          # ... und so lange still: Pause (nach etwa 2 s Stille; kurze Breaks im Lied nicht)
HOLD_S = 6.0           # so lange gilt Musik nach dem letzten guten Befund noch (leise Stellen,
                       # Pause zwischen zwei Liedern: an der Wand 12:26 standen die Figuren 16 s)
LOUDER_DB = 6.0    # Musik ist mindestens so viel lauter als die Ruhe im Raum ...
LOUD_DB = -35.0    # ... oder ohnehin so laut (dBFS), auch wenn sie schon beim Start lief
LEVEL_S = 4.0      # Lautstaerke: mittlere Energie der letzten Sekunden
FLOOR_RISE_DB = 0.01   # je Schaetzung (4 je Sekunde): die Ruhe darf langsam lauter werden
MIN_BEAT_S = 3.0   # so viel Ton braucht es mindestens fuer eine Schaetzung
UPDATE_S = 0.25
MAX_HZ = 8000.0
BASS_HZ = 200.0    # Bassdrum und Bass: hier sitzt der Schlag (die Hi-Hat liegt oft dazwischen)
BASS_WEIGHT = 3.0  # fuer das Tempo zaehlt der Bass dreifach


@dataclass
class BeatState:
    bpm: float
    phase: float   # Bruchteil des laufenden Schlags, 0 = auf dem Schlag
    music: bool
    clarity: float
    level_db: float = -120.0   # mittlere Energie der letzten Sekunden
    floor_db: float = -120.0   # Ruhe im Raum
    bass: float = 0.0          # Anteil des Basses am neu einsetzenden Klang (0..1)


class BeatTracker:
    def __init__(self, sample_rate: int = SAMPLE_RATE, block: int = BLOCK,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._rate = sample_rate / block          # Kurvenpunkte je Sekunde
        self._block = block
        self._clock = clock
        self._window = np.hanning(block).astype(np.float32)
        self._top = int(MAX_HZ / (sample_rate / block))
        self._bass = max(2, int(round(BASS_HZ / (sample_rate / block))))
        self._prev = None
        self._env = deque(maxlen=int(HISTORY_S * self._rate))
        self._low = deque(maxlen=int(HISTORY_S * self._rate))
        self._levels = deque(maxlen=int(HISTORY_S * self._rate))
        self._floor = None
        self._recent = -120.0
        self._bass_share = 0.0
        self._history = deque(maxlen=int(STEADY_S / UPDATE_S))
        self._share = 0.0
        self._mean_clarity = 0.0
        self._loud_now, self._quiet_now, self._quiet_since = False, True, None
        self._good = None  # (BPM, Zeit eines Schlags), zuletzt sicher erkannt
        self._steady_bpm = None
        self._last_good = 0.0
        self._last_t = None
        self._lock = threading.Lock()
        self._music = False
        self._cached = None
        self._cached_at = None

    def feed(self, block, t=None) -> None:
        """Ein Block Ton (float, -1..1); t = Zeitpunkt seines Endes (sonst jetzt)."""
        x = np.asarray(block, dtype=np.float32)[-self._block:]
        if len(x) < self._block:
            x = np.concatenate([np.zeros(self._block - len(x), dtype=np.float32), x])
        mag = np.log1p(100.0 * np.abs(np.fft.rfft(x * self._window))[1:self._top])
        rise = np.zeros_like(mag) if self._prev is None else np.maximum(0.0, mag - self._prev)
        self._prev = mag
        low = float(rise[:self._bass].sum())
        level = 10.0 * math.log10(float(np.mean(x * x)) + 1e-12)
        with self._lock:
            self._levels.append(level)
            self._env.append(float(rise.sum()) + (BASS_WEIGHT - 1.0) * low)
            self._low.append(low)
            self._last_t = self._clock() if t is None else t

    def state(self, now=None) -> BeatState:
        now = self._clock() if now is None else now
        if self._cached is not None and now - self._cached_at < UPDATE_S:
            return self._with_phase(self._cached, now)
        with self._lock:
            env = np.array(self._env, dtype=float)
            low = np.array(self._low, dtype=float)
            levels = np.array(self._levels, dtype=float)
            last_t = self._last_t
        loud = self._loud(levels)
        raw = float(env.sum() - (BASS_WEIGHT - 1.0) * low.sum())  # env zaehlt den Bass dreifach
        # Bass je Frequenzlinie im Vergleich zum Mittel aller Linien (1 = gleich viel)
        lines_all, lines_bass = self._top - 1, self._bass
        self._bass_share = (float(low.sum()) / lines_bass) / (raw / lines_all) if raw > 0 else 0.0
        est = self._estimate(env, low, last_t)
        self._decide(est, loud, now)
        self._cached = self._trusted(est)
        self._cached_at = now
        return self._with_phase(self._cached, now)

    def _decide(self, est, loud: bool, now: float) -> None:
        bpm, beat_t, clarity = est
        self._history.append((bpm if beat_t is not None else None, clarity))
        found = [b for b, _ in self._history if b is not None]
        share, self._steady_bpm = 0.0, None
        if len(self._history) >= self._history.maxlen // 2 and found:
            median = float(np.median(found))
            same = [b for b in found if abs(b / median - 1.0) <= STEADY_TOL]
            share = len(same) / len(self._history)
            self._steady_bpm = float(np.mean(same)) if same else None
        mean_clarity = float(np.mean([c for _, c in self._history])) if self._history else 0.0
        good = share >= STEADY_ON and mean_clarity >= CLARITY_ON
        self._share, self._mean_clarity = share, mean_clarity
        if self._quiet_now:
            self._quiet_since = now if self._quiet_since is None else self._quiet_since
        else:
            self._quiet_since = None
        if self._music and self._quiet_since is not None and now - self._quiet_since >= PAUSE_S:
            # Pause oder Liedwechsel: sofort Schluss, und das naechste Lied wird frisch gemessen
            # (Owner 2026-12-05: man soll sehen, dass die Wand wirklich auf Musik reagiert)
            self._music = False
            self._forget()
            return
        if not self._music:
            if good and loud and self._loud_now:
                self._music, self._last_good = True, now
                self._good = None
        elif (share >= STEADY_OFF and mean_clarity >= CLARITY_KEEP) or loud:
            # Laeuft es laut weiter, ist es noch Musik, auch wenn der Beat gerade schwach ist
            # (an der Wand 5.12.: Strophe mit Klarheit 0, die Figuren blieben stehen)
            self._last_good = now
        elif now - self._last_good > HOLD_S:
            self._music = False

    def _forget(self) -> None:
        """Vergisst Takt und Tempo (nicht die Ruhe im Raum)."""
        self._history.clear()
        self._good, self._steady_bpm, self._share = None, None, 0.0
        with self._lock:
            self._env.clear()
            self._low.clear()

    def _trusted(self, est):
        """Mit Musik: nur Schaetzungen nahe am ruhigen Tempo uebernehmen; sonst laeuft der
        zuletzt sichere Takt weiter (Tempo und Schlag), statt auf 141 BPM zu springen."""
        if not self._music:
            return est
        bpm, beat_t, clarity = est
        steady = self._steady_bpm
        if (beat_t is not None and steady is not None and self._share >= STEADY_ON
                and self._mean_clarity >= CLARITY_KEEP and clarity >= CLARITY_ON
                and abs(bpm / steady - 1.0) <= TRUST_TOL):
            self._good = (steady, beat_t)
        elif self._good is None:
            self._good = (steady or bpm, beat_t)
        return (self._good[0], self._good[1], clarity)

    def _with_phase(self, est, now) -> BeatState:
        bpm, beat_t, clarity = est
        floor = self._floor if self._floor is not None else -120.0
        if beat_t is None:
            return BeatState(bpm, 0.0, False, clarity, self._recent, floor, self._bass_share)
        phase = ((now - beat_t) * bpm / 60.0) % 1.0
        return BeatState(bpm, phase, self._music, clarity, self._recent, floor, self._bass_share)

    def _loud(self, levels) -> bool:
        """Ist es deutlich lauter als die Ruhe im Raum (oder ohnehin laut)?"""
        if len(levels) == 0:
            self._loud_now, self._quiet_now = False, True
            return False

        def mean_db(part):  # mittlere Energie: ein Median uebersaehe Schlagzeug zwischen Pausen
            return 10.0 * math.log10(float(np.mean(10.0 ** (part / 10.0))) + 1e-12)
        recent = mean_db(levels[-int(LEVEL_S * self._rate):])
        self._recent = recent
        second = mean_db(levels[-int(self._rate):])
        global _LAST_FLOOR
        if self._floor is None:
            self._floor = second if _LAST_FLOOR is None else min(_LAST_FLOOR, second)
        elif self._music:
            # Waehrend Musik laeuft, steigt die Ruhe nicht: sonst kroch sie an der Wand von -45
            # auf -37 dB, und jede leisere Stelle im Lied galt als Pause (5.12., 17:47)
            self._floor = min(self._floor, second)
        else:
            self._floor = min(self._floor + FLOOR_RISE_DB, second)
        _LAST_FLOOR = self._floor  # bleibt fuer den naechsten Start der Anwendung
        self._loud_now = second >= self._floor + LOUDER_DB or second >= LOUD_DB
        half = mean_db(levels[-int(QUIET_WINDOW_S * self._rate):])
        self._quiet_now = half < self._floor + QUIET_DB and half < LOUD_DB
        return recent >= self._floor + LOUDER_DB or recent >= LOUD_DB

    @staticmethod
    def _refine(acf, lag: int) -> float:
        """Genauer: die Spitze beim vierfachen (sonst drei-, zweifachen) Abstand, geteilt."""
        n = len(acf)
        for m in (4, 3, 2, 1):
            centre = m * lag
            if centre + 3 >= n:
                continue
            lo, hi = max(1, centre - m), min(n - 2, centre + m)
            i = lo + int(np.argmax(acf[lo:hi + 1]))
            a, b, c = acf[i - 1], acf[i], acf[i + 1]
            denom = a - 2 * b + c
            return (i + (0.5 * (a - c) / denom if denom != 0 else 0.0)) / m
        return float(lag)

    def _tempo(self, curve):
        """(Schlagabstand in Kurvenpunkten, Klarheit 0..1) oder None, wenn die Kurve flach ist."""
        # Langsame Lautstaerkeaenderungen weg: nur was ueber dem gleitenden Mittel liegt
        k = max(1, int(0.25 * self._rate))
        local = np.convolve(curve, np.ones(k) / k, mode="same")
        e = np.maximum(0.0, curve - local)
        # Jeder Schlag ist ein einzelner Punkt; liegt der Abstand zwischen zwei Punkten,
        # verfehlt die Suche ihn. Etwas breiter gemacht, trifft sie auch Bruchteile.
        e = np.convolve(e, (0.25, 0.5, 0.25), mode="same")
        e = e - e.mean()
        n = len(e)
        acf = np.correlate(e, e, mode="full")[n - 1:]
        if acf[0] <= 0:
            return None
        acf = acf / acf[0]
        lo = int(math.floor(60.0 * self._rate / BPM_MAX))
        hi = int(math.ceil(60.0 * self._rate / BPM_MIN))

        def at(x: float) -> float:  # Autokorrelation zwischen zwei Punkten
            i = int(x)
            if i + 1 >= n:
                return 0.0
            return float(acf[i] + (x - i) * (acf[i + 1] - acf[i]))

        best, best_score = None, -1.0
        for lag in np.arange(lo, hi + 0.01, 0.25):  # Viertelschritte: schnelle Tempi fallen
            bpm = 60.0 * self._rate / lag             # sonst zwischen zwei Punkte
            prior = math.exp(-0.5 * (math.log2(bpm / PREFER_BPM) / 0.4) ** 2)
            # Der echte Schlag passt auf ein bis vier Schlaege und meist auf den halben (Hi-Hat).
            # Ein falsches Tempo im Verhaeltnis 2:3 (1.5 Schlaege) passt nur auf jedes zweite
            # Vielfache und nicht auf den halben Abstand.
            multiples = [at(m * lag) for m in (1, 2, 3, 4) if m * lag < n - 1]
            score = (sum(multiples) / len(multiples) + 0.5 * at(lag / 2)) * (0.6 + 0.4 * prior)
            if score > best_score:
                best, best_score = lag, score
        return self._refine(acf, int(round(best))), float(max(0.0, at(best)))

    def _estimate(self, env, low, last_t):
        if len(env) < MIN_BEAT_S * self._rate or last_t is None:
            return PREFER_BPM, None, 0.0
        n = len(env)
        # Zuerst der Bass allein: dort fehlt die Hi-Hat zwischen den Schlaegen, die sonst ein
        # Tempo im Verhaeltnis 2:3 vortaeuschen kann. Ohne klaren Bass das ganze Spektrum.
        found = self._tempo(low)
        if found is None or found[1] < 0.3:  # Bass ohne klaren Takt: das ganze Spektrum
            found = self._tempo(env) or found
        if found is None:
            return PREFER_BPM, None, 0.0
        lag, clarity = found
        bpm = 60.0 * self._rate / lag
        # Kamm ueber dem Bass: wo liegen die Schlaege? Versatz p (Kurvenpunkte) vor dem letzten
        comb = low if low.sum() > 0 else env
        beats = int((n - 1) / lag)
        best_p, best_sum = 0, -1.0
        for p in range(int(math.ceil(lag))):
            idx = [n - 1 - int(round(p + j * lag)) for j in range(beats)]
            total = sum(comb[i] for i in idx if i >= 0)
            if total > best_sum:
                best_p, best_sum = p, total
        beat_t = last_t - best_p / self._rate
        return bpm, beat_t, clarity


class BeatListener:
    """Mikrofon und Takterkennung zusammen; der Ton geht blockweise direkt an den Tracker."""

    def __init__(self, ring_factory=None, tracker=None) -> None:
        self.tracker = tracker or BeatTracker()
        self._ring_factory = ring_factory
        self._ring = None

    def start(self) -> None:
        from app.driver.audio.mic import MicRing
        factory = self._ring_factory or (lambda on_block: MicRing(on_block=on_block))
        self._ring = factory(self.tracker.feed)
        self._ring.start()

    def state(self, now=None) -> BeatState:
        return self.tracker.state(now)

    def level_now(self) -> float:
        """Lautstaerke der letzten Zehntelsekunde in dBFS (fuer schnelle Reaktionen)."""
        if self._ring is None:
            return -120.0
        x = self._ring.latest()
        x = x - x.mean()
        return 10.0 * math.log10(float(np.mean(x * x)) + 1e-12)

    def close(self) -> None:
        if self._ring is not None:
            self._ring.close()
            self._ring = None
