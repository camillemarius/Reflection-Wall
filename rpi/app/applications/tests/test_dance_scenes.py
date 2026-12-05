import unittest

from app.applications import dance_routines as r
from app.applications.dance_app import HEAD, put_fig
from app.applications.dance_scenes import END_COL, SCENE_LEN, SCENES, Stage
from app.driver.display.segments import COLS, new_buffer


def stage(place=12):
    def dance(buf, col):
        put_fig(buf, col, r.MOVES["grund"][0])
    return Stage(place=place, dance=dance)


def frame(name, k, q=0, place=12):
    b = new_buffer()
    SCENES[name](b, k, q, stage(place))
    return b


def heads(b):
    # Kopf von vorne oder seitlich; die Rueckansicht (ein O) saehe aus wie ein Fenster
    shapes = {HEAD["F"], HEAD["SR"], HEAD["SL"]}
    return sorted({c for row in range(4) for c in range(COLS) if b[row * COLS + c] in shapes})


def lit_cols(b, rows=range(4)):
    return sorted({c for r in rows for c in range(COLS) if b[r * COLS + c]})


class SceneTest(unittest.TestCase):
    def test_every_scene_draws_valid_moving_frames(self):
        for name in SCENES:
            for place in r.PLACES:
                frames = [frame(name, k, q, place) for k in range(SCENE_LEN) for q in range(4)]
                for b in frames:
                    self.assertEqual(len(b), 96)
                    self.assertTrue(all(0 <= m <= 0xFFFF for m in b))
                self.assertGreater(len({tuple(b) for b in frames}), 8, (name, place))

    def test_house_is_pushed_in_from_the_right_and_out_to_the_left(self):
        from app.applications.dance_scenes import BOX, FULL_CELL

        def house_left(k):
            b = frame("haus", k)
            windows = [c for c in range(COLS) if b[2 * COLS + c] in (BOX, FULL_CELL)]
            return min(windows) if windows else None
        self.assertIsNone(house_left(1))            # erst geht er hinaus
        entering = [house_left(k) for k in (7, 9, 11)]
        self.assertTrue(entering[0] > entering[1] > entering[2], entering)
        self.assertEqual(house_left(16), house_left(22))  # Party: es steht
        leaving = [house_left(k) for k in (25, 27)]
        self.assertTrue(leaving[0] > leaving[1], leaving)

    def test_he_is_on_stage_except_in_the_boat_or_off_stage(self):
        for name in SCENES:
            for k in range(SCENE_LEN):
                count = len(heads(frame(name, k)))
                self.assertLessEqual(count, 1, (name, k))
                if name in ("herz", "boxen") or (name == "rakete" and k >= 12):
                    self.assertEqual(count, 1, (name, k))

    def test_he_ducks_when_the_plane_flies_over_him(self):
        ducks = [k for k in range(SCENE_LEN) if frame("flugzeug", k)[COLS + 12] == HEAD["F"]]
        self.assertTrue(ducks)                      # Kopf eine Zeile tiefer
        self.assertNotIn(0, ducks)
        self.assertNotIn(SCENE_LEN - 1, ducks)

    def test_heart_beats_and_floats_away(self):
        on, off = frame("herz", 10), frame("herz", 11)
        self.assertGreater(sum(1 for m in on if m), sum(1 for m in off if m))
        self.assertLess(len(lit_cols(frame("herz", 31), rows=(2, 3))), len(lit_cols(frame("herz", 26), rows=(2, 3))))

    def test_rocket_countdown_then_launch(self):
        self.assertNotEqual(frame("rakete", 14), frame("rakete", 16))
        self.assertTrue(any(frame("rakete", 21)[c] for c in (10, 11)))
        self.assertFalse(any(frame("rakete", 30)[COLS * 2 + c] for c in (10, 11)))

    def test_end_positions(self):
        self.assertEqual(END_COL["boot"](12), 26)
        self.assertEqual(END_COL["haus"](6), -2)
        self.assertEqual(END_COL["herz"](18), 18)


class SceneInShowTest(unittest.TestCase):
    def test_about_every_fourth_number_and_never_two_in_a_row(self):
        plan = [e[1] for e in r.MusicShow(seed=8).entries(200)]
        scenes = [m for m in plan if m.startswith("szene:")]
        self.assertTrue(30 <= len(scenes) <= 70, len(scenes))
        for a, b in zip(plan, plan[1:]):
            self.assertFalse(a.startswith("szene:") and b.startswith("szene:"))
        self.assertEqual({m[6:] for m in scenes}, set(SCENES))
        self.assertFalse(plan[0].startswith("szene:"))

    def test_after_a_scene_he_walks_back_to_a_place(self):
        entries = r.MusicShow(seed=8).entries(200)
        for prev, nxt in zip(entries, entries[1:]):
            self.assertEqual(nxt[0], prev[0] + prev[5])     # lueckenlos
            self.assertEqual(nxt[3], prev[4])               # er geht von dort weiter, wo er ist
            if prev[1].startswith("szene:"):
                self.assertIn(nxt[4], r.PLACES)

    def test_no_jump_between_numbers(self):
        show = r.MusicShow(seed=3)
        entries = show.entries(80)
        last = None
        for h in range(r.GREET, r.GREET + entries[-1][0]):
            cols = heads(show.frame(h, 0))
            if cols and last is not None:
                self.assertLessEqual(abs(cols[0] - last), 8, h)
            last = cols[0] if cols else None  # nicht zu sehen (Boot, neben der Buehne): neu


if __name__ == "__main__":
    unittest.main()
