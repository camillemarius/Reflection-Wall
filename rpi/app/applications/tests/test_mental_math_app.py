import random
import unittest

from app.applications import mental_math_app as mm
from app.applications.mental_math_app import MentalMathApp, answer_frame, new_question
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopApp, StopSignal
from app.ui.buttons import BT4, BT5, BT6


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class Display:
    def __init__(self):
        self.shown = []

    def show_cells(self, cells):
        self.shown.append(list(cells))


class Buttons:
    """Druecken nach Plan: chooser(Aufgabe, links, rechts) gibt BT5/BT6/None; nach n Aufgaben BT4."""

    def __init__(self, clock, app, chooser, rounds):
        self.clock, self.app, self.chooser, self.rounds = clock, app, chooser, rounds
        self.asked = 0
        self.pending = None

    def get(self, timeout):
        self.clock.now += timeout or 0
        q = self.app.current
        if q is not None and q is not self.pending:
            self.pending = q
            self.asked += 1
            if self.asked > self.rounds:
                return BT4
            return self.chooser(*q)
        return None

    def drain(self):
        pass


class Spy(MentalMathApp):
    """Merkt sich die gerade gestellte Aufgabe, damit der Test weiss, was richtig ist."""

    current = None


def play(chooser, rounds):
    clock = FakeClock()
    display = Display()
    app = Spy(clock=clock, rng=random.Random(7))
    real = mm.new_question
    levels = []

    def spy(level, rng):
        q = real(level, rng)
        app.current = q
        levels.append(level)
        return q

    mm.new_question = spy
    try:
        ctx = AppContext(display, Buttons(clock, app, chooser, rounds), Activity(), StopSignal())
        try:
            app.run(ctx)
        except StopApp:
            pass
    finally:
        mm.new_question = real
    return display, levels


def right(task, left, r):
    return BT5 if left == task.answer else BT6


def wrong(task, left, r):
    return BT6 if left == task.answer else BT5


class QuestionTest(unittest.TestCase):
    def test_every_level_has_one_right_and_one_wrong_answer_that_fit(self):
        rng = random.Random(1)
        for level in range(1, mm.LEVELS + 1):
            for _ in range(300):
                task, left, right_ = new_question(level, rng)
                self.assertEqual([left, right_].count(task.answer), 1, task)
                self.assertGreater(min(left, right_), 0)
                self.assertEqual(task.answer, round(task.answer))
                self.assertLessEqual(len(task.text) + 4, mm.COLS, task)
                expr = task.text.replace("X", "*").replace(":", "/")
                if "%" in expr:
                    p, base = expr.split("% VON ")
                    self.assertEqual(int(p) * int(base) / 100, task.answer)
                else:
                    self.assertEqual(eval(expr), task.answer, task)  # nur Ziffern und + - * / ()

    def test_answer_frame_shows_the_solution(self):
        task = mm.Task("7 X 8", 56)
        frame = answer_frame(2, 4, task, "falsch")
        self.assertNotEqual(frame, answer_frame(2, 4, task, "richtig"))
        self.assertTrue(any(frame[mm.COLS:2 * mm.COLS]))
        self.assertIn(mm.GLYPHS["="], frame[mm.COLS:2 * mm.COLS])


class MentalMathAppTest(unittest.TestCase):
    def test_right_answers_make_it_harder(self):
        _, levels = play(right, 12)
        self.assertEqual(levels[0], 1)
        self.assertEqual(levels[3], 2)
        self.assertEqual(max(levels), 5)

    def test_wrong_answers_make_it_easier_but_not_below_one(self):
        _, levels = play(wrong, 5)
        self.assertEqual(set(levels), {1})

    def test_time_runs_out_and_solution_is_shown(self):
        display, levels = play(lambda *q: None, 2)
        self.assertEqual(len(levels), 3)  # nach Ablauf der Zeit kommt die naechste Aufgabe
        zeit = answer_frame(1, 0, mm.Task("1 + 1", 2), "zeit")
        self.assertTrue(any(f[2 * mm.COLS:3 * mm.COLS] == zeit[2 * mm.COLS:3 * mm.COLS]
                            for f in display.shown))

    def test_time_bar_shrinks(self):
        display, _ = play(lambda *q: None, 1)
        bars = [sum(1 for m in f[3 * mm.COLS:] if m) for f in display.shown]
        self.assertEqual(bars[0], mm.COLS)
        self.assertTrue(any(0 < n < mm.COLS for n in bars))


if __name__ == "__main__":
    unittest.main()
