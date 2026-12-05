import unittest

import numpy as np

from app.driver.audio.beat import BLOCK, BeatListener, BeatTracker

SR = 44100


def music(bpm, secs=10.0, offset=0.1, seed=0, noise=0.01, hat=True):
    """Bassdrum auf jedem Schlag, Hi-Hat dazwischen, leises Rauschen."""
    rng = np.random.default_rng(seed)
    n = int(secs * SR)
    x = rng.normal(0, noise, n)
    period = 60 / bpm
    t = np.arange(int(0.12 * SR)) / SR
    kick = 0.6 * np.sin(2 * np.pi * (60 + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 25)
    m = int(0.03 * SR)
    hh = rng.normal(0, 0.15, m) * np.exp(-np.arange(m) / SR * 150)
    beat = offset
    while beat < secs:
        i = int(beat * SR)
        x[i:i + len(kick)] += kick[:max(0, n - i)]
        if hat:
            j = int((beat + period / 2) * SR)
            x[j:j + m] += hh[:max(0, n - j)]
        beat += period
    return x.astype(np.float32)


def track(x):
    tracker = BeatTracker(clock=lambda: 0.0)
    blocks = len(x) // BLOCK
    for k in range(blocks):
        tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=(k + 1) * BLOCK / SR)
    now = blocks * BLOCK / SR
    return tracker.state(now), now


def phase_error(state, now, bpm, offset):
    true = ((now - offset) * bpm / 60) % 1
    return ((state.phase - true + 0.5) % 1) - 0.5


class BeatTrackerTest(unittest.TestCase):
    def test_tempo_and_beat_position(self):
        for bpm in (90, 100, 116, 128, 140, 155):
            for offset in (0.1, 0.33):
                state, now = track(music(bpm, offset=offset))
                self.assertTrue(state.music, bpm)
                self.assertLess(abs(state.bpm - bpm), 1.0, (bpm, state.bpm))
                self.assertLess(abs(phase_error(state, now, bpm, offset)), 0.1, bpm)

    def test_bass_only(self):
        state, now = track(music(120, hat=False))
        self.assertLess(abs(state.bpm - 120), 1.0)
        self.assertLess(abs(phase_error(state, now, 120, 0.1)), 0.1)

    def test_no_music(self):
        rng = np.random.default_rng(5)
        self.assertFalse(track(rng.normal(0, 0.01, 10 * SR).astype(np.float32))[0].music)
        self.assertFalse(track(np.zeros(10 * SR, dtype=np.float32))[0].music)
        x = rng.normal(0, 0.01, 10 * SR)
        for start in np.sort(rng.uniform(0, 9.8, 25)):  # unregelmaessig, wie Sprechen
            i = int(start * SR)
            x[i:i + int(0.15 * SR)] += rng.normal(0, 0.1, int(0.15 * SR))
        self.assertFalse(track(x.astype(np.float32))[0].music)

    def test_needs_a_few_seconds_first(self):
        state, _ = track(music(120, secs=2.0))
        self.assertFalse(state.music)

    def test_phase_runs_on_between_estimates(self):
        tracker = BeatTracker(clock=lambda: 0.0)
        x = music(120)
        for k in range(len(x) // BLOCK):
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=(k + 1) * BLOCK / SR)
        now = len(x) // BLOCK * BLOCK / SR
        a = tracker.state(now)
        b = tracker.state(now + 0.125)  # ein Viertel Schlag spaeter, noch dieselbe Schaetzung
        self.assertAlmostEqual((b.phase - a.phase) % 1, 0.25, places=2)


class BeatListenerTest(unittest.TestCase):
    def test_feeds_blocks_and_closes(self):
        rings = []

        class Ring:
            def __init__(self, on_block):
                self.on_block, self.closed = on_block, False
                rings.append(self)

            def start(self):
                pass

            def close(self):
                self.closed = True

        listener = BeatListener(ring_factory=Ring)
        listener.start()
        x = music(120)
        for k in range(len(x) // BLOCK):
            rings[0].on_block(x[k * BLOCK:(k + 1) * BLOCK])
        self.assertTrue(listener.state().music)
        listener.close()
        self.assertTrue(rings[0].closed)


if __name__ == "__main__":
    unittest.main()
