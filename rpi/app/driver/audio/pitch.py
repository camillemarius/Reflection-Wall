# driver/audio/pitch.py
# Tonhoehe aus dem Mikrofon (fuer das Stimmgeraet). Verfahren nach McLeod (NSDF): Das Signal wird
# mit sich selbst verschoben verglichen; bei der Verschiebung um eine Schwingungsdauer passt es
# am besten. Anders als die FFT allein findet das auch bei Instrumenten mit starken Obertoenen
# den Grundton. Eine Parabel durch die drei besten Punkte gibt Bruchteile einer Abtastung und
# damit Genauigkeit unter einem Cent.
import math

import numpy as np

from app.driver.audio.spectrum import SAMPLE_RATE

F_MIN = 60.0     # tiefe E-Saite des Basses 41 Hz geht nicht, die Gitarre (82 Hz) schon
F_MAX = 1500.0
CLARITY = 0.85   # wie periodisch der Ton sein muss (1 = rein periodisch, Rauschen deutlich weniger)
MIN_RMS_DB = -50.0
A4 = 440.0
# Deutsche Notennamen; ein Kreuz zeigt die Wand nicht (H statt B, CIS statt C#)
NAMES = ("C", "CIS", "D", "DIS", "E", "F", "FIS", "G", "GIS", "A", "B", "H")


def detect(samples, sample_rate: int = SAMPLE_RATE, f_min: float = F_MIN,
           f_max: float = F_MAX, clarity: float = CLARITY):
    """Grundfrequenz in Hz oder None (zu leise, kein klarer Ton)."""
    x = np.asarray(samples, dtype=np.float64)
    x = x - x.mean()
    n = len(x)
    energy = float(np.dot(x, x))
    if n == 0 or 10 * math.log10(energy / n + 1e-20) < MIN_RMS_DB:
        return None
    size = 1 << (2 * n - 1).bit_length()
    spec = np.fft.rfft(x, size)
    acf = np.fft.irfft(spec * np.conj(spec), size)[:n]
    sq = x * x
    cum = np.concatenate([[0.0], np.cumsum(sq)])
    # m(tau) = Summe x[j]^2 + x[j+tau]^2 ueber die Ueberlappung
    taus = np.arange(n)
    m = (cum[n] - cum[taus]) + cum[n - taus]
    nsdf = 2.0 * acf / np.maximum(m, 1e-20)
    lo = max(2, int(sample_rate / f_max))
    hi = min(n - 2, int(sample_rate / f_min) + 1)
    if hi <= lo:
        return None
    # Spitzen nach dem ersten Abstieg unter null; die erste, die nahe an die beste kommt, gilt
    below = np.nonzero(nsdf[lo:hi] < 0)[0]
    if len(below) == 0:
        return None
    start = lo + int(below[0])
    region = nsdf[start:hi]
    peaks = [i for i in range(1, len(region) - 1)
             if region[i] > 0 and region[i] >= region[i - 1] and region[i] > region[i + 1]]
    if not peaks:
        return None
    best = max(region[i] for i in peaks)
    if best < clarity:
        return None
    i = next(i for i in peaks if region[i] >= 0.9 * best) + start
    a, b, c = nsdf[i - 1], nsdf[i], nsdf[i + 1]
    denom = a - 2 * b + c
    shift = 0.5 * (a - c) / denom if denom != 0 else 0.0
    return sample_rate / (i + shift)


def note_of(freq: float) -> tuple:
    """(Name, Oktave, Abweichung in Cent -50..+50) zum naechsten Halbton."""
    midi = 69 + 12 * math.log2(freq / A4)
    nearest = int(round(midi))
    cents = (midi - nearest) * 100
    return NAMES[nearest % 12], nearest // 12 - 1, cents
