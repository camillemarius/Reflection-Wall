# driver/audio/spectrum.py
# Vom Mikrofon zu Balkenhoehen: FFT, Baender, automatische Verstaerkung, Fallen und Spitzen.
#
# So arbeiten auch die Anzeigen an Partys: Ein Stueck Ton (hier 4096 Werte, knapp 0.1 s) geht durch
# eine schnelle Fourier-Transformation (FFT). Sie zerlegt es in Frequenzen von 0 bis zur halben
# Abtastrate, in Schritten von 44100/4096 = 10.8 Hz. Diese Linien werden zu Baendern
# zusammengefasst, die nach oben breiter werden (wie das Gehoer: jede Oktave gleich viel Platz).
# Die Energie eines Bandes in dB ergibt die Hoehe seines Balkens. Aeltere Geraete nahmen dafuer
# analoge Bandfilter (etwa den Chip MSGEQ7 mit sieben Baendern), das Ergebnis ist dasselbe.
import math

import numpy as np

SAMPLE_RATE = 44100
FFT_SIZE = 4096
F_LOW = 50.0      # darunter liefert ein kleines USB-Mikrofon kaum etwas
F_HIGH = 14000.0
EPS = 1e-12


def band_edges(bands: int, low: float = F_LOW, high: float = F_HIGH) -> list:
    """bands + 1 Grenzen in Hz, gleich weit auf der logarithmischen Achse."""
    ratio = (high / low) ** (1.0 / bands)
    return [low * ratio ** i for i in range(bands + 1)]


class Spectrum:
    """Pegel je Band in dB (bezogen auf Vollaussteuerung) aus den letzten FFT_SIZE Werten."""

    def __init__(self, bands: int, sample_rate: int = SAMPLE_RATE, fft_size: int = FFT_SIZE,
                 low: float = F_LOW, high: float = F_HIGH) -> None:
        self.bands = bands
        self.fft_size = fft_size
        self._window = np.hanning(fft_size).astype(np.float32)
        # Parseval: Summe der Linien eines Bandes = mittlere Leistung (Vollaussteuerung = 0 dB)
        self._norm = fft_size * float((self._window ** 2).sum()) / 2.0
        step = sample_rate / fft_size
        top = fft_size // 2
        self.ranges = []
        for lo, hi in zip(band_edges(bands, low, high)[:-1], band_edges(bands, low, high)[1:]):
            # Jedes Band bekommt mindestens eine Linie, auch wenn es schmaler ist als 10.8 Hz
            start = min(top, max(1, int(round(lo / step))))
            end = min(top + 1, max(start + 1, int(round(hi / step))))
            self.ranges.append((start, end))

    def levels_db(self, samples) -> np.ndarray:
        x = np.asarray(samples, dtype=np.float32)[-self.fft_size:]
        if len(x) < self.fft_size:
            x = np.concatenate([np.zeros(self.fft_size - len(x), dtype=np.float32), x])
        x = x - x.mean()  # Gleichanteil des Mikrofons weg
        power = np.abs(np.fft.rfft(x * self._window)) ** 2 / self._norm
        sums = np.array([power[s:e].sum() for s, e in self.ranges])
        return 10.0 * np.log10(sums + EPS)


def rms_db(samples) -> float:
    """Gesamtpegel in dBFS (0 = Vollaussteuerung)."""
    x = np.asarray(samples, dtype=np.float32)
    if len(x) == 0:
        return 10.0 * math.log10(EPS)
    x = x - x.mean()
    return 10.0 * math.log10(float(np.mean(x * x)) + EPS)


class BarMeter:
    """Macht aus dB je Band ruhige Balkenhoehen 0..steps.

    Grundrauschen: je Band die leiseste Stelle, die langsam wieder steigt. Was nur wenig
    darueber liegt (gate_db), bleibt dunkel; ein stiller Raum zeigt also keine Balken.
    Verstaerkung: der lauteste Abstand zum Rauschen der letzten Sekunden fuellt die Hoehe; leise
    Musik wird so gross, laute kippt nicht ueber. Unter min_span_db wird nicht weiter verstaerkt.
    Balken springen sofort hoch und fallen langsam (fall Stufen je Bild). Die Spitze bleibt
    hold Bilder stehen und sinkt dann um peak_fall je Bild.
    """

    def __init__(self, bands: int, steps: int = 12, gate_db: float = 4.0,
                 floor_rise_db: float = 0.005, min_span_db: float = 18.0,
                 span_fall_db: float = 0.08, fall: float = 0.6, hold: int = 15,
                 peak_fall: float = 0.25) -> None:
        self.bands = bands
        self.steps = steps
        self._gate = gate_db
        self._floor_rise = floor_rise_db
        self._min_span = min_span_db
        self._span_fall = span_fall_db
        self._fall = fall
        self._hold = hold
        self._peak_fall = peak_fall
        self._floor = None
        self._span = min_span_db
        self._shown = [0.0] * bands
        self._peaks = [0.0] * bands
        self._held = [0] * bands

    def update(self, db) -> tuple:
        """Gibt (Hoehen, Spitzen) zurueck, je eine ganze Zahl 0..steps pro Band."""
        db = np.asarray(db, dtype=float)
        if self._floor is None:
            self._floor = db.copy()
        self._floor = np.minimum(self._floor + self._floor_rise, db)
        above = np.maximum(0.0, db - self._floor - self._gate)
        self._span = max(self._min_span, float(above.max()), self._span - self._span_fall)
        target = np.minimum(1.0, above / self._span) * self.steps
        heights, peaks = [], []
        for i, value in enumerate(target):
            shown = max(float(value), self._shown[i] - self._fall)
            self._shown[i] = shown
            if shown >= self._peaks[i]:
                self._peaks[i], self._held[i] = shown, self._hold
            elif self._held[i] > 0:
                self._held[i] -= 1
            else:
                self._peaks[i] = max(shown, self._peaks[i] - self._peak_fall)
            heights.append(int(round(shown)))
            peaks.append(int(round(self._peaks[i])))
        return heights, peaks
