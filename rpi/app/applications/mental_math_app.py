# applications/mental_math_app.py
# KOPFRECHNEN: eine zufaellige Rechenaufgabe, im Kopf rechnen, BT5 zeigt die Loesung,
# BT5 noch einmal die naechste Aufgabe. Kein Zeitdruck, keine Punkte, keine Eingabe.
# Die Aufgaben mischen alles: Plus, Minus, Einmaleins, Teilen, Prozent, Quadrate, Klammern.
import random
from typing import NamedTuple

from app.driver.display.segments import (
    A, B, C, COLS, D1, D2, DPB, F, G1, G2, H, J, K, L, M, new_buffer,
)
from app.driver.display.ascii_map import ASCII_16SEG
from app.ui.buttons import BT5

KINDS = 5                 # Sorten von Aufgaben, von leicht (1) bis knifflig (5)

# Zeichen, die der Wand fehlen
GLYPHS = {"=": G1 | G2 | D1 | D2, "?": A | B | G2 | L | DPB, "!": B | C | DPB,
          "%": F | J | K | C, "(": J | M, ")": H | K}


class Task(NamedTuple):
    text: str        # "7 X 8"
    answer: int


def _task(level: int, rng: random.Random) -> Task:
    r = rng.randint
    if level == 1:
        if rng.random() < 0.5:
            a, b = r(2, 50), r(2, 49)
            return Task(f"{a} + {b}", a + b)
        a = r(10, 99)
        b = r(2, a - 1)
        return Task(f"{a} - {b}", a - b)
    if level == 2:
        a, b = r(2, 10), r(2, 10)
        if rng.random() < 0.6:
            return Task(f"{a} X {b}", a * b)
        return Task(f"{a * b} : {a}", b)
    if level == 3:
        kind = rng.choice(("plus", "minus", "geteilt"))
        if kind == "plus":
            a, b = r(25, 99), r(25, 99)
            return Task(f"{a} + {b}", a + b)
        if kind == "minus":
            a = r(101, 300)
            b = r(12, a - 10)
            return Task(f"{a} - {b}", a - b)
        a, b = r(3, 12), r(11, 20)
        return Task(f"{a * b} : {a}", b)
    if level == 4:
        kind = rng.choice(("mal", "prozent", "klammer"))
        if kind == "mal":
            a, b = r(12, 49), r(3, 9)
            return Task(f"{a} X {b}", a * b)
        if kind == "prozent":
            p = rng.choice((10, 20, 25, 50, 75))
            base = rng.choice([n for n in range(20, 401, 4) if n * p % 100 == 0])
            return Task(f"{p}% VON {base}", base * p // 100)
        a, b, c = r(2, 9), r(2, 9), r(2, 12)
        return Task(f"{a} X {b} + {c}", a * b + c)
    kind = rng.choice(("quadrat", "mal", "klammer"))
    if kind == "quadrat":
        a = r(11, 25)
        return Task(f"{a} X {a}", a * a)
    if kind == "mal":
        a, b = r(11, 19), r(11, 19)
        return Task(f"{a} X {b}", a * b)
    a, b, c = r(12, 40), r(12, 40), r(3, 9)
    return Task(f"({a} + {b}) X {c}", (a + b) * c)


def random_task(rng: random.Random) -> Task:
    return _task(rng.randint(1, KINDS), rng)


def _line(buf: list, row: int, text: str) -> None:
    """Zentriert; = ? % ( ) zeichnet die Wand selbst (die Schrift kennt sie nicht)."""
    col = (COLS - len(text)) // 2
    for ch in text:
        if 0 <= col < COLS:
            buf[row * COLS + col] = GLYPHS.get(ch, ASCII_16SEG.get(ch, 0))
        col += 1


def task_frame(task: Task) -> list:
    buf = new_buffer()
    _line(buf, 1, f"{task.text} = ?")
    _line(buf, 3, "BT5 LOESUNG")
    return buf


def solution_frame(task: Task) -> list:
    buf = new_buffer()
    _line(buf, 1, f"{task.text} = {task.answer}")
    _line(buf, 3, "BT5 NAECHSTE")
    return buf


class MentalMathApp:
    name = "KOPFRECHNEN"
    hint = "BT5 LOESUNG"

    def __init__(self, rng=None) -> None:
        self._rng = rng or random.Random()

    def run(self, ctx) -> None:
        while True:
            task = random_task(self._rng)
            for frame in (task_frame(task), solution_frame(task)):
                ctx.display.show_cells(frame)
                while ctx.wait_button() != BT5:
                    pass
