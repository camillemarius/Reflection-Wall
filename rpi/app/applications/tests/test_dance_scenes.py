import unittest

from app.applications import dance_routines as r
from app.applications.dance_scenes import SCENES, WITH_DANCER
from app.driver.display.segments import COLS, new_buffer


def frame(name, k, q=0, dancer=None):
    b = new_buffer()
    SCENES[name](b, k, q, dancer)
    return b


def lit_cols(b, row=None):
    rows = range(4) if row is None else (row,)
    return sorted({c for r in rows for c in range(COLS) if b[r * COLS + c]})


class SceneTest(unittest.TestCase):
    def test_every_scene_draws_valid_frames_and_moves(self):
        for name in SCENES:
            frames = [frame(name, k, q) for k in range(16) for q in range(4)]
            for b in frames:
                self.assertEqual(len(b), 96)
                self.assertTrue(all(0 <= m <= 0xFFFF for m in b))
            self.assertTrue(any(any(b) for b in frames), name)
            self.assertGreaterEqual(len({tuple(b) for b in frames}), 2, name)  # etwas bewegt sich

    def test_plane_flies_left_to_right(self):
        starts = [min(lit_cols(frame("flugzeug", k), 2) or [99]) for k in (5, 8, 11)]
        self.assertLess(starts[0], starts[1])
        self.assertLess(starts[1], starts[2])

    def test_heart_beats_on_the_beat(self):
        on, off = frame("herz", 4), frame("herz", 5)
        self.assertGreater(sum(1 for m in on if m), sum(1 for m in off if m))

    def test_rocket_counts_down_then_rises_and_fireworks_follow(self):
        self.assertNotEqual(frame("rakete", 0), frame("rakete", 2))  # 3, 2
        top_rows = [min((r for r in range(4) for c in (11, 12) if frame("rakete", k)[r * COLS + c]),
                        default=None) for k in (5, 7)]
        self.assertEqual(top_rows[0], 0)
        self.assertTrue(any(frame("rakete", k) for k in (12, 14)))

    def test_scenes_with_a_dancer_call_him(self):
        for name in WITH_DANCER:
            called = []
            frame(name, 3, 0, lambda b, col: called.append(col))
            self.assertEqual(len(called), 1, name)


class SceneInShowTest(unittest.TestCase):
    def test_about_every_fourth_number_and_never_two_in_a_row(self):
        show = r.MusicShow(seed=8)
        plan = [show.routine_at(n * r.PHRASE)[0] for n in range(200)]
        scenes = [m for m in plan if m.startswith("szene:")]
        self.assertTrue(30 <= len(scenes) <= 70, len(scenes))
        for a, b in zip(plan, plan[1:]):
            self.assertFalse(a.startswith("szene:") and b.startswith("szene:"))
        self.assertEqual({m[6:] for m in scenes}, set(SCENES))
        self.assertFalse(plan[0].startswith("szene:"))  # nach der Begruessung wird zuerst getanzt


if __name__ == "__main__":
    unittest.main()
