import random
import unittest

from app.applications import eyes_app as ea
from app.applications.eyes_app import EyesApp, face
from app.driver.audio.beat import BeatState
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopApp, StopSignal
from app.ui.buttons import BT4, BT5


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Display:
    def __init__(self, clock):
        self.clock, self.shown, self.levels = clock, [], []

    def show_cells(self, cells):
        self.shown.append((round(self.clock.now - 100.0, 2), list(cells)))

    def set_levels(self, levels):
        self.levels.append((round(self.clock.now - 100.0, 2), levels[0]))


class Buttons:
    """wait laesst die Uhr vorgehen; script = {Zeit seit Start: Taste}; ab stop_at BT4."""

    def __init__(self, clock, stop_at, script=None):
        self.clock, self.stop_at, self.script, self.start = clock, stop_at, dict(script or {}), clock.now

    def get(self, timeout):
        target = self.clock.now + (timeout or 0)
        for at in sorted(self.script):
            if self.clock.now <= self.start + at <= target:
                self.clock.now = self.start + at
                return self.script.pop(at)
        self.clock.now = target
        return BT4 if self.clock.now - self.start >= self.stop_at else None

    def drain(self):
        pass


class Sense:
    """Mikrofon zum Vorgeben: level(t) in dBFS, music(t), Ruhe -46 dB."""

    def __init__(self, clock, level=lambda t: -46.0, music=lambda t: False):
        self.clock, self.level, self.music, self.start_t = clock, level, music, clock.now
        self.closed = False

    def start(self):
        pass

    def state(self, now):
        t = now - self.start_t
        return BeatState(120.0, (t * 2) % 1, self.music(t), 0.5, -40.0, -46.0, 1.0)

    def level_now(self):
        return self.level(self.clock.now - self.start_t)

    def close(self):
        self.closed = True


def play(stop_at, present=lambda t: True, sense=None, script=None):
    clock = FakeClock()
    display = Display(clock)
    start = clock.now
    activity = Activity(person_present=lambda: present(clock.now - start))
    ctx = AppContext(display, Buttons(clock, stop_at, script), activity, StopSignal())
    s = sense(clock) if sense else None
    app = EyesApp(sense_factory=(lambda: s) if s else None, clock=clock, rng=random.Random(3))
    try:
        app.run(ctx)
    except StopApp:
        pass
    return display, s


def kinds(display):
    """Welche Gesichter wann: (Zeit, Art) fuer die bekannten Arten."""
    known = {}
    for kind in ("zu", "schreck", "gluecklich"):
        known[tuple(face(kind))] = kind
    for z in range(8):
        known[tuple(face("schlaf", z=z))] = "schlaf"
    return [(t, known.get(tuple(cells), "anders")) for t, cells in display.shown]


class FaceTest(unittest.TestCase):
    def test_frames(self):
        for kind in ("offen", "blinzeln", "zu", "schlaf", "schreck", "gluecklich", "zwinkern",
                     "muede"):
            cells = face(kind, px=2)
            self.assertEqual(len(cells), 96)
            self.assertTrue(any(cells), kind)
            self.assertTrue(all(0 <= m <= 0xFFFF for m in cells))

    def test_pupil_moves_and_eyes_are_where_they_should_be(self):
        left, right = face("offen", px=0), face("offen", px=2)
        self.assertNotEqual(left, right)
        for c0 in ea.EYES:
            for row in (1, 2):
                self.assertTrue(left[row * 24 + c0 + 1] & ea.PUPIL == ea.PUPIL)
                self.assertTrue(left[row * 24 + c0 + 2] & ea.PUPIL == ea.PUPIL)
                self.assertTrue(right[row * 24 + c0 + 4] & ea.PUPIL == ea.PUPIL)
            self.assertTrue(left[24 + c0 + 2] & ea.DPB)  # Lichtpunkt

    def test_happy_eyes_bob_with_the_beat(self):
        self.assertNotEqual(face("gluecklich", phase=0.2), face("gluecklich", phase=0.7))

    def test_wink_closes_one_eye(self):
        wink = face("zwinkern", px=1)
        self.assertNotEqual(wink, face("offen", px=1))
        self.assertNotEqual(wink, face("zu"))


class EyesAppTest(unittest.TestCase):
    def test_falls_asleep_when_nobody_is_there_and_wakes_up(self):
        display, _ = play(40.0, present=lambda t: t >= 30.0)
        seen = kinds(display)
        asleep = [t for t, k in seen if k == "schlaf"]
        self.assertTrue(asleep and 19.9 <= asleep[0] <= 20.2, asleep[:3])
        self.assertIn((20.0, ea.DIM), [(round(t), lv) for t, lv in display.levels])
        self.assertTrue(any(k != "schlaf" for t, k in seen if t >= 30.0))
        self.assertEqual(display.levels[-1][1], ea.BRIGHT)  # beim Verlassen wieder hell

    def test_looks_around_and_blinks(self):
        display, _ = play(30.0)
        frames = {tuple(c) for _, c in display.shown}
        self.assertGreaterEqual(len(frames), 4)  # verschiedene Blickrichtungen und Blinzeln
        self.assertIn("zu", [k for _, k in kinds(display)])

    def test_a_bang_startles_her(self):
        display, _ = play(10.0, sense=lambda clock: Sense(clock, level=lambda t: -20.0 if 5.0 <= t < 5.1 else -46.0))
        startles = [t for t, k in kinds(display) if k == "schreck"]
        self.assertTrue(startles and 5.0 <= startles[0] <= 5.1)
        self.assertFalse([t for t, k in kinds(display) if k == "schreck" and t > 6.5])

    def test_music_makes_her_happy(self):
        display, sense = play(10.0, sense=lambda clock: Sense(clock, level=lambda t: -30.0,
                                                               music=lambda t: t >= 3.0))
        happy = [t for t, k in kinds(display) if k == "gluecklich"]
        self.assertTrue(happy and happy[0] >= 3.0)
        self.assertGreater(len(happy), 10)  # wippt im Takt
        self.assertTrue(sense.closed)

    def test_bored_after_a_minute_of_nothing(self):
        display, _ = play(70.0)
        lids = {tuple(face("muede", px=p)) for p in range(3)}
        late = [t for t, c in display.shown if tuple(c) in lids]
        self.assertTrue(late and late[0] >= ea.BORED_AFTER_S)

    def test_bt5_winks(self):
        display, _ = play(8.0, script={4.0: BT5})
        winks = {tuple(face("zwinkern", px=p)) for p in range(3)}
        self.assertTrue(any(tuple(c) in winks and 4.0 <= t <= 4.7 for t, c in display.shown))


class PersonPresentTest(unittest.TestCase):
    def test_none_without_radar(self):
        self.assertIsNone(Activity().person_present())
        self.assertTrue(Activity(person_present=lambda: 1).person_present())


if __name__ == "__main__":
    unittest.main()
