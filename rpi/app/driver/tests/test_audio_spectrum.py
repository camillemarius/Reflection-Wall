import unittest

import numpy as np

from app.driver.audio.mic import MicError, MicRing
from app.driver.audio.spectrum import (
    FFT_SIZE, SAMPLE_RATE, BarMeter, Spectrum, band_edges, rms_db,
)


def sine(freq, amp=0.5, n=FFT_SIZE):
    t = np.arange(n) / SAMPLE_RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def band_of(spectrum, freq):
    edges = band_edges(spectrum.bands)
    for i in range(spectrum.bands):
        if edges[i] <= freq < edges[i + 1]:
            return i
    raise AssertionError(freq)


class SpectrumTest(unittest.TestCase):
    def test_edges_are_logarithmic(self):
        edges = band_edges(24)
        self.assertEqual(len(edges), 25)
        self.assertAlmostEqual(edges[0], 50.0)
        self.assertAlmostEqual(edges[-1], 14000.0, places=3)
        ratios = [b / a for a, b in zip(edges, edges[1:])]
        self.assertAlmostEqual(min(ratios), max(ratios))

    def test_every_band_has_at_least_one_bin(self):
        for bands in (12, 24):
            for start, end in Spectrum(bands).ranges:
                self.assertGreater(end, start)

    def test_sine_lands_in_its_band(self):
        spectrum = Spectrum(24)
        for freq in (120.0, 440.0, 1000.0, 3000.0, 9000.0):
            levels = spectrum.levels_db(sine(freq))
            self.assertEqual(int(np.argmax(levels)), band_of(spectrum, freq), freq)

    def test_full_scale_sine_is_about_minus_3_db(self):
        levels = Spectrum(24).levels_db(sine(1000.0, amp=1.0))
        self.assertAlmostEqual(float(levels.max()), -3.0, delta=1.0)
        self.assertAlmostEqual(rms_db(sine(1000.0, amp=1.0)), -3.0, delta=0.1)

    def test_dc_is_ignored(self):
        levels = Spectrum(12).levels_db(np.full(FFT_SIZE, 0.3, dtype=np.float32))
        self.assertLess(float(levels.max()), -100.0)

    def test_short_input_is_padded(self):
        levels = Spectrum(12).levels_db(sine(1000.0, n=1000))
        self.assertEqual(len(levels), 12)
        self.assertGreater(float(levels.max()), -30.0)


class BarMeterTest(unittest.TestCase):
    def test_quiet_room_stays_dark(self):
        meter = BarMeter(3)
        rng = np.random.default_rng(1)
        for _ in range(200):
            heights, peaks = meter.update(-60 + rng.normal(0, 1, 3))
        self.assertEqual(max(heights), 0)

    def test_loud_band_fills_and_others_stay_low(self):
        meter = BarMeter(3)
        for _ in range(40):
            meter.update([-60, -60, -60])
        for _ in range(10):  # weicher Anstieg: ein paar Bilder bis zur vollen Hoehe
            heights, peaks = meter.update([-60, -10, -60])
        self.assertEqual(heights[1], 12)
        self.assertEqual(heights[0], heights[2])  # Nachbarn bekommen gleich viel ab
        self.assertGreater(heights[0], 0)
        self.assertLess(heights[0], 12)
        self.assertEqual(peaks[1], 12)

    def test_without_smoothing_neighbours_stay_dark(self):
        meter = BarMeter(3, smooth=0.0)
        for _ in range(40):
            meter.update([-60, -60, -60])
        meter.update([-60, -20, -60])
        heights, _ = meter.update([-60, -20, -60])
        self.assertEqual(heights, [0, 12, 0])

    def test_spread_keeps_flat_input_flat(self):
        meter = BarMeter(5)
        self.assertEqual(meter._spread(np.full(5, 4.0)).tolist(), [4.0] * 5)
        out = meter._spread(np.array([0.0, 0.0, 8.0, 0.0, 0.0]))
        self.assertEqual(out.tolist(), [0.0, 2.0, 4.0, 2.0, 0.0])

    def test_bars_fall_slowly_and_peak_holds(self):
        meter = BarMeter(1, attack=1.0, fall=1.0, hold=3, peak_fall=1.0)
        for _ in range(40):
            meter.update([-60])
        meter.update([-20])
        meter.update([-20])
        meter.update([-60])  # Mittel der letzten zwei Bilder ist noch laut
        seen = [meter.update([-60]) for _ in range(6)]
        heights = [h[0] for h, _ in seen]
        peaks = [p[0] for _, p in seen]
        self.assertEqual([b - a for a, b in zip(heights, heights[1:])], [-1] * 5)
        self.assertEqual(peaks, [12, 12, 11, 10, 9, 8])  # zwei Bilder stehen, dann sinkt sie

    def test_small_signal_is_not_blown_up(self):
        meter = BarMeter(1, attack=1.0, min_span_db=18.0, gate_db=0.0)
        for _ in range(40):
            meter.update([-60])
        meter.update([-51])
        heights, _ = meter.update([-51])  # 9 dB ueber dem Rauschen: halbe Hoehe
        self.assertEqual(heights, [6])


class FakeStream:
    def __init__(self, fail=False, **kwargs):
        if fail:
            raise RuntimeError("Gerät belegt")
        self.kwargs = kwargs
        self.events = []

    def start(self):
        self.events.append("start")

    def stop(self):
        self.events.append("stop")

    def close(self):
        self.events.append("close")


class RealNoiseTest(unittest.TestCase):
    """Echtes Rauschen durch FFT und Meter: einzelne Linien schwanken um 10 dB und mehr."""

    def _run(self, frames, signal=None):
        rng = np.random.default_rng(7)
        spectrum, meter = Spectrum(24), BarMeter(24)
        hop = SAMPLE_RATE // 30  # 30 Bilder je Sekunde, die Fenster ueberlappen wie am Pi
        noise = rng.normal(0, 0.005, FFT_SIZE + hop * frames).astype(np.float32)  # ~ -46 dBFS
        lit = []
        for i in range(frames):
            x = noise[i * hop:i * hop + FFT_SIZE]
            if signal is not None and i >= frames - 10:
                x = x + signal
            heights, _ = meter.update(spectrum.levels_db(x))
            lit.append(sum(heights))
        return lit, heights

    def test_steady_noise_stays_dark(self):
        lit, _ = self._run(1800)  # eine Minute
        self.assertEqual(sum(lit), 0, [v for v in lit if v])

    def test_quiet_tone_over_noise_shows(self):
        _, heights = self._run(300, sine(1000.0, amp=0.03))
        self.assertGreaterEqual(max(heights), 8)
        self.assertEqual(sorted(heights)[-6], 0)  # nur das Band des Tons und Nachbarn


class MicRingTest(unittest.TestCase):
    def test_keeps_the_newest_samples(self):
        streams = []
        ring = MicRing(size=8, stream_factory=lambda **kw: streams.append(FakeStream(**kw))
                       or streams[-1])
        ring.start()
        callback = streams[0].kwargs["callback"]
        callback(np.arange(5, dtype=np.float32).reshape(-1, 1), 5, None, None)
        callback(np.arange(5, 11, dtype=np.float32).reshape(-1, 1), 6, None, None)
        self.assertEqual(ring.latest().tolist(), [3, 4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(ring.blocks, 2)
        ring.close()
        self.assertEqual(streams[0].events, ["start", "stop", "close"])
        ring.close()  # zweimal schliessen schadet nicht

    def test_open_error_becomes_mic_error(self):
        ring = MicRing(stream_factory=lambda **kw: FakeStream(fail=True))
        with self.assertRaises(MicError):
            ring.start()
        ring.close()


if __name__ == "__main__":
    unittest.main()
