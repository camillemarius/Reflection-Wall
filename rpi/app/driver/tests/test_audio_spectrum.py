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
        for _ in range(30):
            meter.update([-60, -60, -60])
        heights, peaks = meter.update([-60, -20, -60])
        self.assertEqual(heights, [0, 12, 0])
        self.assertEqual(peaks[1], 12)

    def test_bars_fall_slowly_and_peak_holds(self):
        meter = BarMeter(1, fall=1.0, hold=3, peak_fall=1.0)
        for _ in range(30):
            meter.update([-60])
        meter.update([-20])
        seen = [meter.update([-60]) for _ in range(6)]
        self.assertEqual([h[0] for h, _ in seen], [11, 10, 9, 8, 7, 6])
        self.assertEqual([p[0] for _, p in seen], [12, 12, 12, 11, 10, 9])

    def test_small_signal_is_not_blown_up(self):
        meter = BarMeter(1, min_span_db=18.0, gate_db=0.0)
        for _ in range(30):
            meter.update([-60])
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
