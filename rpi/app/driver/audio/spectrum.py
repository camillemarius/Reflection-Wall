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

    Rauschen schwankt in einer einzelnen FFT-Linie stark (oft 10 dB und mehr). Darum:
    Grundrauschen je Band aus einem Mittel ueber etwa drei Sekunden (slow); faellt es, folgt
    die Grenze sofort, steigt es, nur langsam (floor_rise_db je Bild, 0.3 dB/s). In den ersten
    warmup Bildern lernt das Meter das Rauschen und zeigt nichts. Angezeigt wird ein gleitendes
    Mittel (fast, attack je Bild): es steigt weich an statt zu springen; Rauschspitzen liegen
    darin unter 7 dB ueber dem Mittel (gemessen, test_audio_spectrum). Erst was gate_db
    darueber liegt, wird zum Balken; ein stiller Raum bleibt dunkel.
    Verstaerkung: der lauteste Abstand zum Rauschen der letzten Sekunden fuellt die Hoehe; leise
    Musik wird so gross, laute kippt nicht ueber. Unter min_span_db wird nicht weiter verstaerkt.
    Ruhig eingestellt (Owner 2026-12-05: "zu hektisch"): Balken fallen um fall Stufen je Bild
    (ganze Hoehe in gut 1.5 s), die Spitze bleibt hold Bilder (1 s) stehen und sinkt dann um
    peak_fall je Bild. Dazu glaettet smooth ueber benachbarte Baender (Owner: "Glaetten").
    """

    def __init__(self, bands: int, steps: int = 12, gate_db: float = 9.0,
                 floor_rise_db: float = 0.01, slow: float = 0.01, warmup: int = 30,
                 min_span_db: float = 18.0,
                 span_fall_db: float = 0.08, attack: float = 0.35, fall: float = 0.25,
                 hold: int = 30, peak_fall: float = 0.1, smooth: float = 0.5) -> None:
        self.bands = bands
        self.steps = steps
        self._gate = gate_db
        self._floor_rise = floor_rise_db
        self._slow_k = slow
        self._warmup = warmup
        self._frames = 0
        self._min_span = min_span_db
        self._span_fall = span_fall_db
        self._attack = attack
        self._smooth = smooth
        self._fall = fall
        self._hold = hold
        self._peak_fall = peak_fall
        self._fast = None
        self._slow = None
        self._floor = None
        self._span = min_span_db
        self._shown = [0.0] * bands
        self._peaks = [0.0] * bands
        self._held = [0] * bands

    def _spread(self, values: np.ndarray) -> np.ndarray:
        """Glaettet ueber benachbarte Baender: jedes Band behaelt 1 - smooth, je smooth/2 kommt
        von links und rechts (am Rand vom Band selbst). Nachbarn bewegen sich so gemeinsam."""
        if self._smooth <= 0 or len(values) < 2:
            return values
        padded = np.concatenate([values[:1], values, values[-1:]])
        side = self._smooth / 2.0
        return (1.0 - self._smooth) * values + side * (padded[:-2] + padded[2:])

    def update(self, db) -> tuple:
        """Gibt (Hoehen, Spitzen) zurueck, je eine ganze Zahl 0..steps pro Band."""
        power = 10.0 ** (np.asarray(db, dtype=float) / 10.0)
        if self._fast is None:
            self._fast, self._slow = power.copy(), power.copy()
        self._fast = self._fast + self._attack * (power - self._fast)
        self._frames += 1
        # Anfangs echter Durchschnitt aller Bilder, danach gleitend (etwa drei Sekunden)
        k = max(self._slow_k, 1.0 / self._frames)
        self._slow = self._slow + k * (power - self._slow)
        fast_db = 10.0 * np.log10(self._fast + EPS)
        slow_db = 10.0 * np.log10(self._slow + EPS)
        if self._frames <= self._warmup:  # erst das Rauschen kennenlernen, dann anzeigen
            self._floor = slow_db
            above = np.zeros_like(slow_db)
        else:
            self._floor = np.minimum(self._floor + self._floor_rise, slow_db)
            above = np.maximum(0.0, fast_db - self._floor - self._gate)
        above = self._spread(above)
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
