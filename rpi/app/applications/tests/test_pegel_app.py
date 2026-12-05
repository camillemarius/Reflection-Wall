import unittest

import numpy as np

from app.applications.pegel_app import (
    LANES, LEVELS, PegelApp, draw_columns, draw_level, mirror_columns,
)
from app.driver.display.segments import A, D1, D2, G1, G2, VD, VU
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopSignal, run_app
from app.ui.buttons import BT4, BT5


class FakeDisplay:
    def __init__(self):
        self.cells = []
        self.lines = []

    def show_cells(self, cells):
        self.cells.append(list(cells))

    def show_lines(self, lines, dots_own_cell=False):
        self.lines.append(list(lines))


class Buttons:
    """Spielt eine Liste ab: None = keine Taste bei dieser Abfrage."""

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
        self.now += 0.01
        return self.now


class FakeMic:
    def __init__(self, fail=False, loud=True):
        self.fail, self.loud = fail, loud
        self.closed = False
        self.calls = 0

    def start(self):
        if self.fail:
            raise RuntimeError("kein Geraet")

    def latest(self):
        self.calls += 1
        t = np.arange(4096) / 44100
        amp = 0.5 if self.loud and self.calls > 35 else 0.0005  # erst Rauschen lernen
        return (amp * np.sin(2 * np.pi * 1000 * t)).astype(np.float32)

    def close(self):
        self.closed = True


def run(app, buttons, activity=None):
    display = FakeDisplay()
    ctx = AppContext(display, buttons, activity or Activity(), StopSignal())
    return run_app(app, ctx), display


class DrawTest(unittest.TestCase):
    def test_column_grows_from_the_bottom(self):
        buf = draw_columns([1, 4] + [0] * 22, [0] * 24)
        self.assertEqual(buf[3 * 24 + 0], D1 | D2)
        self.assertEqual(buf[3 * 24 + 1], A | G1 | G2 | D1 | D2)
        self.assertEqual(buf[2 * 24 + 1], D1 | D2)
        self.assertEqual(sum(1 for m in buf if m), 3)

    def test_full_column_and_peak(self):
        buf = draw_columns([LEVELS, 2], [LEVELS, 6])
        self.assertEqual([buf[r * 24] for r in range(4)], [A | G1 | G2 | D1 | D2] * 4)
        self.assertEqual(buf[2 * 24 + 1], A)  # Spitze auf Stufe 6 = oberer Strich der Zeile 2

    def test_mirror_puts_the_bass_in_the_middle(self):
        out = mirror_columns(list(range(1, 13)))
        self.assertEqual(out[11], 1)
        self.assertEqual(out[12], 1)
        self.assertEqual(out[0], 12)
        self.assertEqual(out[23], 12)

    def test_level_bar(self):
        buf = draw_level(4, 9)
        lanes = VU[0] | VD[0], VU[1] | VD[1], VU[2] | VD[2]
        self.assertEqual(buf[0], lanes[0] | lanes[1] | lanes[2])
        self.assertEqual(buf[1], lanes[0])
        self.assertEqual(buf[2], lanes[2])  # Spitze bei 9 = dritte Spur der Stelle 2
        self.assertEqual(buf[3 * 24 + 1], lanes[0])
        self.assertEqual(sum(1 for m in buf if m), 12)
        full = draw_level(LANES, LANES)
        self.assertTrue(all(full))


class PegelAppTest(unittest.TestCase):
    def test_shows_bars_and_closes_the_mic_on_bt4(self):
        mic = FakeMic()
        freed = []
        app = PegelApp(mic_factory=lambda: mic, free_mic=lambda: freed.append(1), clock=Clock(), fps=1000)
        result, display = run(app, Buttons([None] * 300 + [BT4]))
        self.assertEqual(result, "back")
        self.assertTrue(mic.closed)
        self.assertEqual(freed, [1])
        self.assertEqual(display.lines[0], ["MIKROFON WIRD", "VORBEREITET"])
        self.assertTrue(any(any(c) for c in display.cells[2:]))

    def test_bt5_cycles_through_the_three_views(self):
        mic = FakeMic()
        app = PegelApp(mic_factory=lambda: mic, clock=Clock(), fps=1000)
        script = [None, None, BT5, None, None, BT5, None, None, BT5, None, BT4]
        result, display = run(app, Buttons(script))
        self.assertEqual(result, "back")
        titles = [c for c in display.cells if sum(1 for m in c if m) and not any(c[48:])
                  and not any(c[:24]) and any(c[24:48])]
        self.assertGreaterEqual(len(titles), 4)

    def test_missing_mic_shows_a_message(self):
        mic = FakeMic(fail=True)
        result, display = run(PegelApp(mic_factory=lambda: mic, clock=Clock(), fps=1000), Buttons([BT4]))
        self.assertEqual(result, "back")
        self.assertEqual(display.lines[-1], ["KEIN MIKROFON", "BT4 ZURUECK"])

    def test_loud_sound_counts_as_activity(self):
        touched = []

        class Spy(Activity):
            def touch(self):
                touched.append(1)
                super().touch()

        loud = PegelApp(mic_factory=lambda: FakeMic(loud=True), clock=Clock(), fps=1000)
        run(loud, Buttons([None] * 300 + [BT4]), Spy())
        count_loud = len(touched)
        touched.clear()
        quiet = PegelApp(mic_factory=lambda: FakeMic(loud=False), clock=Clock(), fps=1000)
        run(quiet, Buttons([None] * 300 + [BT4]), Spy())
        self.assertGreater(count_loud, len(touched))
        self.assertLessEqual(len(touched), 1)  # nur der Druck auf BT4


if __name__ == "__main__":
    unittest.main()
