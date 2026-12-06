import random
import unittest

from app.applications import mental_math_app as mm
from app.applications.mental_math_app import MentalMathApp, random_task, solution_frame, task_frame
from app.driver.display.ascii_map import ASCII_16SEG
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopApp, StopSignal
from app.ui.buttons import BT4, BT5, BT6


class Display:
    def __init__(self):
        self.shown = []

    def show_cells(self, cells):
        self.shown.append(list(cells))


class Buttons:
    def __init__(self, presses):
        self.presses = list(presses)

    def get(self, timeout):
        return self.presses.pop(0) if self.presses else BT4

    def drain(self):
        pass


def play(presses):
    display = Display()
    ctx = AppContext(display, Buttons(presses), Activity(), StopSignal())
    with_stop = MentalMathApp(rng=random.Random(4))
    try:
        with_stop.run(ctx)
    except StopApp:
        pass
    return display


class TaskTest(unittest.TestCase):
    def test_tasks_are_right_and_fit_on_the_wall(self):
        rng = random.Random(1)
        kinds = set()
        for _ in range(2000):
            task = random_task(rng)
            line = f"{task.text} = {task.answer}"
            self.assertLessEqual(len(line), mm.COLS, task)
            self.assertGreater(task.answer, 0)
            for ch in line:
                self.assertTrue(ch in ASCII_16SEG or ch in mm.GLYPHS, (ch, task))
            expr = task.text.replace("X", "*").replace(":", "/")
            if "%" in expr:
                p, base = expr.split("% VON ")
                self.assertEqual(int(p) * int(base) / 100, task.answer)
            else:
                self.assertEqual(eval(expr), task.answer, task)  # nur Ziffern und + - * / ()
            kinds.add(task.text.split()[1] if not task.text.startswith("(") else "()")
        self.assertTrue({"+", "-", "X", ":", "VON", "()"} <= kinds, kinds)

    def test_frames(self):
        task = mm.Task("7 X 8", 56)
        q, s = task_frame(task), solution_frame(task)
        self.assertNotEqual(q, s)
        row1 = s[mm.COLS:2 * mm.COLS]
        self.assertIn(mm.GLYPHS["="], row1)
        self.assertIn(ASCII_16SEG["5"], row1)
        self.assertNotIn(ASCII_16SEG["5"], q[mm.COLS:2 * mm.COLS])
        self.assertIn(mm.GLYPHS["?"], q[mm.COLS:2 * mm.COLS])


class MentalMathAppTest(unittest.TestCase):
    def test_bt5_shows_solution_then_next_task(self):
        display = play([None, None, BT5, BT6, BT5, BT5])
        self.assertEqual(len(display.shown), 4)  # Aufgabe, Loesung, Aufgabe, Loesung
        first, sol, second = display.shown[:3]
        self.assertNotIn(mm.GLYPHS["?"], sol[mm.COLS:2 * mm.COLS])
        self.assertIn(mm.GLYPHS["?"], second[mm.COLS:2 * mm.COLS])

    def test_waits_without_time_limit(self):
        display = play([None] * 5000 + [BT5])
        self.assertEqual(len(display.shown), 2)


if __name__ == "__main__":
    unittest.main()
