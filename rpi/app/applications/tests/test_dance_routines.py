import unittest

from app.applications import dance_routines as r
from app.applications.dance_app import HEAD, Pz
from app.driver.display.segments import COLS


def heads(cells):
    """Spalten in Zeile 0 oder 1, in denen ein Kopf steht (von vorne, hinten oder seitlich)."""
    shapes = set(HEAD.values())
    return sorted({c for row in (0, 1) for c in range(COLS) if cells[row * COLS + c] in shapes})


class StyleTest(unittest.TestCase):
    def test_style_from_tempo_and_bass(self):
        self.assertEqual(r.style_for(85, 0.5), "RUHIG")
        self.assertEqual(r.style_for(110, 0.1), "POP")
        self.assertEqual(r.style_for(128, 1.5), "CLUB")
        self.assertEqual(r.style_for(140, 1.1), "ROCK")

    def test_every_style_uses_known_moves(self):
        for moves in r.STYLES.values():
            for move in moves:
                self.assertEqual(len(r.MOVES[move]), 8, move)


class PoseTest(unittest.TestCase):
    def test_mirror(self):
        self.assertEqual(r.mirrored(Pz("F", "upout", "hip", "kneeL")),
                         Pz("F", "hip", "upout", "kneeR"))
        self.assertEqual(r.mirrored(Pz("SR", "fwd", "fwd", "stand")), Pz("SL", "fwd", "fwd", "stand"))
        p = Pz("F", "up", "up", "wide")
        self.assertEqual(r.mirrored(r.mirrored(p)), p)

    def test_variants(self):
        move = "zeigen"
        self.assertEqual([r.pose_in(move, "normal", b) for b in range(4)], r.MOVES[move][:4])
        slow = [r.pose_in(move, "langsam", b) for b in range(4)]
        self.assertEqual(slow, [r.MOVES[move][0]] * 2 + [r.MOVES[move][1]] * 2)
        self.assertEqual(r.pose_in(move, "spiegel", 2), r.mirrored(r.MOVES[move][2]))
        self.assertEqual(r.pose_in(move, "spiegel", 0), r.MOVES[move][0])


class MusicShowTest(unittest.TestCase):
    def test_greeting_waves_in_the_middle(self):
        show = r.MusicShow(seed=1)
        self.assertEqual(heads(show.frame(0)), [12])
        self.assertNotEqual(show.frame(0), show.frame(1))  # die Hand winkt

    def test_never_more_than_one_dancer_and_one_outside_scenes(self):
        for style in r.STYLES:
            show = r.MusicShow(seed=5)
            show.set_style(style)
            for h in range(0, 800):
                info = show.routine_at(h - r.GREET) if h >= r.GREET else None
                scene = info is not None and info[0].startswith("szene:")
                # kommt er von neben der Buehne herein, ist er anfangs noch nicht zu sehen
                entering = info is not None and info[3] not in r.PLACES and info[2] < 2
                for q in range(4):
                    cells = show.frame(h, q)
                    self.assertEqual(len(cells), 96)
                    if scene or entering:  # Rueckansicht (ein O) waere hier eine Sonne, ein Rad ...
                        front = {HEAD["F"], HEAD["SR"], HEAD["SL"]}
                        seen = {c for row in (0, 1) for c in range(COLS) if cells[row * COLS + c] in front}
                        self.assertLessEqual(len(seen), 1, (style, h, q))
                    else:
                        self.assertEqual(len(heads(cells)), 1, (style, h, q))

    def test_moves_change_and_he_moves_around(self):
        show = r.MusicShow(seed=2)
        show.set_style("POP")
        numbers = [(e[1], e[2], 0, e[3], e[4]) for e in show.entries(80)
                   if not e[1].startswith("szene:")]
        moves = [n[0] for n in numbers]
        for a, b, c in zip(moves, moves[1:], moves[2:]):
            self.assertNotIn(c, (a, b))
        self.assertEqual({n[1] for n in numbers}, set(r.VARIANTS))
        self.assertTrue(set(r.PLACES) <= {n[4] for n in numbers})
        walks = sum(1 for n in numbers if n[3] != n[4])
        self.assertTrue(10 <= walks <= 40, walks)

    def test_walks_to_the_new_place(self):
        show = r.MusicShow(seed=2)
        for start, move, variant, before, place, length in show.entries(60):
            if before != place and not move.startswith("szene:") and before in r.PLACES:
                h = r.GREET + start
                cols = [heads(show.frame(h + k))[0] for k in range(r.walk_ht(before, place) + 1)]
                self.assertEqual(cols[-1], place)
                steps = [b - a for a, b in zip(cols, cols[1:])]
                self.assertTrue(all((s > 0) == (place > before) or s == 0 for s in steps), cols)
                return
        self.fail("kein Platzwechsel")

    def test_a_number_stays_when_the_style_changes(self):
        show = r.MusicShow(seed=4)
        first = show.routine_at(3)[:2]
        show.set_style("ROCK")
        self.assertEqual(show.routine_at(5)[:2], first)

    def test_waiting_frame_is_one_figure(self):
        self.assertEqual(heads(r.waiting_frame()), [12])


if __name__ == "__main__":
    unittest.main()
