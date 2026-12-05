import unittest

from app.applications import dance_routines as r
from app.applications.dance_app import D6, FULL, T_IDLE, T_UP, Pz
from app.driver.display.segments import COLS


def heads(cells):
    """Spalten in Zeile 0 oder 1, in denen ein Kopf von vorne steht."""
    from app.applications.dance_app import HEAD
    return sorted({c for row in (0, 1) for c in range(COLS) if cells[row * COLS + c] == HEAD["F"]})


class StyleTest(unittest.TestCase):
    def test_style_from_tempo_and_bass(self):
        self.assertEqual(r.style_for(85, 0.5), "RUHIG")
        self.assertEqual(r.style_for(110, 0.1), "POP")
        self.assertEqual(r.style_for(128, 0.45), "CLUB")
        self.assertEqual(r.style_for(140, 0.1), "ROCK")

    def test_every_style_uses_known_moves(self):
        for moves in r.STYLES.values():
            for move in moves:
                self.assertEqual(len(r.MOVES[move]), 8, move)


class MirrorTest(unittest.TestCase):
    def test_mirror(self):
        self.assertEqual(r.mirrored(Pz("F", "upout", "hip", "kneeL")),
                         Pz("F", "hip", "upout", "kneeR"))
        self.assertEqual(r.mirrored(Pz("SR", "fwd", "fwd", "stand")), Pz("SL", "fwd", "fwd", "stand"))
        p = Pz("F", "up", "up", "wide")
        self.assertEqual(r.mirrored(r.mirrored(p)), p)


class MusicShowTest(unittest.TestCase):
    def test_greeting_waves_in_the_middle_then_all_six_dance(self):
        show = r.MusicShow(seed=1)
        self.assertEqual(heads(show.frame(0)), [12])
        self.assertEqual(heads(show.frame(1)), [12])
        self.assertNotEqual(show.frame(0), show.frame(1))  # die Hand winkt
        self.assertEqual(heads(show.frame(r.GREET)), D6)

    def test_never_an_audience_or_bravo_and_never_the_whole_wall(self):
        for style in r.STYLES:
            show = r.MusicShow(seed=5)
            show.set_style(style)
            for h in range(0, 600):
                for q in range(4):
                    cells = show.frame(h, q)
                    self.assertEqual(len(cells), 96)
                    self.assertTrue(all(0 <= m <= 0xFFFF for m in cells))
                    self.assertFalse(all(cells), (style, h))
                    low_rows = cells[2 * COLS:]
                    self.assertLess(sum(1 for m in low_rows if m in (T_IDLE, T_UP)), 12)

    def test_moves_change_and_formations_vary(self):
        show = r.MusicShow(seed=2)
        show.set_style("CLUB")
        plan = [show.routine_at(h) for h in range(0, 16 * 40)]
        numbers = []
        for move, formation, k in plan:
            if k == 0:
                numbers.append((move, formation))
        moves = [m for m, _ in numbers]
        for a, b, c in zip(moves, moves[1:], moves[2:]):
            self.assertNotIn(c, (a, b))
        self.assertGreaterEqual(len({f for _, f in numbers if f}), 4)
        self.assertGreaterEqual(len(set(moves)), 5)

    def test_a_number_stays_when_the_style_changes(self):
        show = r.MusicShow(seed=4)
        first = show.routine_at(3)[:2]
        show.set_style("ROCK")
        self.assertEqual(show.routine_at(5)[:2], first)

    def test_karussell_sets_levels_and_ends_in_the_line(self):
        show = r.MusicShow(seed=0)
        show.set_style("CLUB")
        for h in range(0, 16 * 60):
            move, _, k = show.routine_at(h)
            if move == "karussell":
                self.assertNotEqual(show.levels(h + r.GREET, 0), None)
                break
        else:
            self.fail("kein Karussell in 60 Nummern")
        self.assertEqual(show.levels(0), FULL)

    def test_waiting_frame_is_one_figure(self):
        self.assertEqual(heads(r.waiting_frame()), [12])


if __name__ == "__main__":
    unittest.main()
