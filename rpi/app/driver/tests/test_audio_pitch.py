import math
import unittest

import numpy as np

from app.driver.audio.pitch import detect, note_of
from app.driver.audio.spectrum import FFT_SIZE, SAMPLE_RATE


def cents(f, ref):
    return 1200 * math.log2(f / ref)


def tone(freq, harmonics=(1.0,), amp=0.3, noise=0.0, n=FFT_SIZE, seed=1):
    t = np.arange(n) / SAMPLE_RATE
    x = sum(a * np.sin(2 * np.pi * freq * (k + 1) * t + k) for k, a in enumerate(harmonics))
    x = amp * x / max(1e-9, np.abs(x).max())
    if noise:
        x = x + np.random.default_rng(seed).normal(0, noise, n)
    return x.astype(np.float32)


class DetectTest(unittest.TestCase):
    def test_pure_tones_within_one_cent(self):
        for freq in (82.41, 110.0, 196.0, 261.63, 440.0, 659.26, 1046.5):
            found = detect(tone(freq))
            self.assertIsNotNone(found, freq)
            self.assertLess(abs(cents(found, freq)), 1.0, (freq, found))

    def test_strong_overtones_still_give_the_fundamental(self):
        # Wie eine Gitarrensaite: Obertoene staerker als der Grundton
        for freq in (82.41, 146.83, 329.63):
            found = detect(tone(freq, harmonics=(0.4, 1.0, 0.8, 0.6, 0.3)))
            self.assertLess(abs(cents(found, freq)), 2.0, (freq, found))

    def test_tone_with_room_noise(self):
        found = detect(tone(440.0, amp=0.05, noise=0.005))
        self.assertLess(abs(cents(found, 440.0)), 3.0)

    def test_noise_and_silence_give_nothing(self):
        rng = np.random.default_rng(2)
        self.assertIsNone(detect(rng.normal(0, 0.05, FFT_SIZE).astype(np.float32)))
        self.assertIsNone(detect(np.zeros(FFT_SIZE, dtype=np.float32)))
        self.assertIsNone(detect(tone(440.0, amp=0.001)))  # unter -50 dBFS


class NoteTest(unittest.TestCase):
    def test_names_and_octaves(self):
        self.assertEqual(note_of(440.0)[:2], ("A", 4))
        self.assertEqual(note_of(261.63)[:2], ("C", 4))
        self.assertEqual(note_of(277.18)[:2], ("CIS", 4))
        self.assertEqual(note_of(466.16)[:2], ("B", 4))   # deutsch: B ist das englische Bb
        self.assertEqual(note_of(493.88)[:2], ("H", 4))
        self.assertEqual(note_of(82.41)[:2], ("E", 2))

    def test_cents(self):
        self.assertAlmostEqual(note_of(440.0)[2], 0.0, places=6)
        self.assertAlmostEqual(note_of(440.0 * 2 ** (10 / 1200))[2], 10.0, places=6)
        name, _, c = note_of(440.0 * 2 ** (-49 / 1200))
        self.assertEqual(name, "A")
        self.assertAlmostEqual(c, -49.0, places=6)


if __name__ == "__main__":
    unittest.main()
