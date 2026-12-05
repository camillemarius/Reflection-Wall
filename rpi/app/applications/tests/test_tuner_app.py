import unittest

import numpy as np

from app.applications.tuner_app import MID, TunerApp, idle_frame, tuner_frame
from app.driver.display.segments import VD, VU
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopSignal, run_app
from app.ui.buttons import BT4


class FakeDisplay:
    def __init__(self):
        self.cells = []
        self.lines = []

    def show_cells(self, cells):
        self.cells.append(list(cells))

    def show_lines(self, lines, dots_own_cell=False):
        self.lines.append(list(lines))


class Buttons:
    def __init__(self, script):
        self.script = list(script)

    def get(self, timeout):
        return self.script.pop(0) if self.script else BT4

    def drain(self):
        pass


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        self.now += 0.05
        return self.now


class ToneMic:
    def __init__(self, freqs):
        self.freqs = list(freqs)
        self.closed = False

    def start(self):
        pass

    def latest(self):
        freq = self.freqs.pop(0) if self.freqs else None
        if freq is None:
            return np.zeros(4096, dtype=np.float32)
        t = np.arange(4096) / 44100
        return (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)

    def close(self):
        self.closed = True


def lanes_lit(buf, row):
    lit = []
    for lane in range(71):
        col, part = divmod(lane, 3)
        if buf[row * 24 + col] & (VU[part] | VD[part]) == VU[part] | VD[part]:
            lit.append(lane)
    return lit


class FrameTest(unittest.TestCase):
    def test_in_tune_shows_stimmt_and_a_fat_needle_in_the_middle(self):
        buf = tuner_frame("A", 4, 440.0, 1.0)
        self.assertEqual(lanes_lit(buf, 2), [MID - 1, MID, MID + 1])
        self.assertNotEqual(buf, tuner_frame("A", 4, 440.0, 8.0))  # ausserhalb: STIMMT fehlt

    def test_needle_moves_with_cents(self):
        self.assertEqual(lanes_lit(tuner_frame("A", 4, 446.0, 25.0), 2), [MID + 18])
        self.assertEqual(lanes_lit(tuner_frame("A", 4, 430.0, -50.0), 2), [0])
        self.assertEqual(lanes_lit(tuner_frame("A", 4, 450.0, 50.0), 2), [70])

    def test_idle(self):
        self.assertTrue(any(idle_frame()))


class TunerAppTest(unittest.TestCase):
    def run_app(self, mic, polls):
        display = FakeDisplay()
        ctx = AppContext(display, Buttons([None] * polls + [BT4]), Activity(), StopSignal())
        app = TunerApp(mic_factory=lambda: mic, clock=Clock())
        return run_app(app, ctx), display

    def test_shows_the_note_then_returns_to_idle(self):
        mic = ToneMic([440.0] * 5 + [None] * 60)
        result, display = self.run_app(mic, 60)
        self.assertEqual(result, "back")
        self.assertTrue(mic.closed)
        frames = display.cells
        self.assertTrue(any(lanes_lit(c, 2) == [MID - 1, MID, MID + 1] for c in frames))
        self.assertEqual(frames[-1], idle_frame())  # nach dem Ton und HOLD_S wieder bereit


if __name__ == "__main__":
    unittest.main()
