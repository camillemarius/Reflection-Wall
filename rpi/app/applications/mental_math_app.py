# applications/mental_math_app.py
# KOPFRECHNEN: eine Aufgabe, zwei Antworten zur Wahl (BT5 links, BT6 rechts), ein Zeitbalken.
# Danach steht die Loesung da: RICHTIG oder FALSCH mit der richtigen Zahl, auch wenn die Zeit
# um ist. Wer richtig rechnet, bekommt schwerere Aufgaben (5 Stufen), wer falsch liegt, leichtere.
# Zeile 1: Stufe und Punkte, Zeile 2: Aufgabe, Zeile 3: die beiden Antworten, Zeile 4: Zeit.
# Nach der Loesung geht es nach ein paar Sekunden weiter, BT5 oder BT6 sofort. BT4 ins Menue.
import random
import time
from typing import Callable, NamedTuple

from app.driver.display.segments import (
    A, B, C, COLS, D1, D2, DPB, F, G1, G2, J, K, L, center, new_buffer, put_line,
)
from app.ui.buttons import BT5, BT6

FPS = 10
LEVELS = 5
UP_AFTER = 3              # so viele richtige in Folge: eine Stufe schwerer
TIME_S = (10.0, 12.0, 15.0, 18.0, 20.0)   # Bedenkzeit je Stufe
SHOW_S = 4.0              # so lange steht die Loesung, dann die naechste Aufgabe

# Zeichen, die der Wand fehlen
GLYPHS = {"=": G1 | G2 | D1 | D2, "?": A | B | G2 | L | DPB, "!": B | C | DPB,
          "%": F | J | K | C}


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


def _distractor(task: Task, rng: random.Random) -> int:
    """Eine falsche, aber glaubhafte Antwort: typische Rechenfehler, nie die richtige."""
    n = task.answer
    near = [n + d for d in (-10, 10, -1, 1, -2, 2)]
    if " X " in task.text or " : " in task.text:
        near += [n + d for d in (-3, 3, -4, 4, -6, 6, -9, 9)]
    if n >= 100:
        near += [n + 100, n - 100, n + 20, n - 20]
    choices = [m for m in near if m > 0 and m != n]
    return rng.choice(choices)


def new_question(level: int, rng: random.Random):
    """(Aufgabe, linke Antwort, rechte Antwort)."""
    task = _task(level, rng)
    wrong = _distractor(task, rng)
    left, right = (task.answer, wrong) if rng.random() < 0.5 else (wrong, task.answer)
    return task, left, right


def _line(buf: list, row: int, text: str) -> None:
    """Zentriert; = ? ! % zeichnet die Wand selbst."""
    text = center(text)
    put_line(buf, row, "".join(" " if ch in GLYPHS else ch for ch in text))
    col = 0
    for ch in text:
        if ch == "." and col:
            continue
        if ch in GLYPHS and col < COLS:
            buf[row * COLS + col] = GLYPHS[ch]
        col += 1


def question_frame(level: int, points: int, task: Task, left: int, right: int,
                   remaining: float, total: float) -> list:
    buf = new_buffer()
    put_line(buf, 0, f"STUFE {level}")
    score = f"PUNKTE {points}"
    put_line(buf, 0, score, col=COLS - len(score))
    _line(buf, 1, f"{task.text} = ?")
    a, b = f"BT5 {left}", f"BT6 {right}"
    put_line(buf, 2, a + " " * max(2, COLS - len(a) - len(b)) + b)
    filled = round(COLS * max(0.0, min(1.0, remaining / total)))
    for col in range(filled):
        buf[3 * COLS + col] |= D1 | D2
    return buf


def answer_frame(level: int, points: int, task: Task, verdict: str) -> list:
    buf = new_buffer()
    put_line(buf, 0, f"STUFE {level}")
    score = f"PUNKTE {points}"
    put_line(buf, 0, score, col=COLS - len(score))
    _line(buf, 1, f"{task.text} = {task.answer}")
    _line(buf, 2, {"richtig": "RICHTIG!", "falsch": "LEIDER FALSCH",
                   "zeit": "ZEIT UM"}[verdict])
    return buf


class MentalMathApp:
    name = "KOPFRECHNEN"
    hint = "BT5 ODER BT6 WAEHLEN"

    def __init__(self, clock: Callable[[], float] = time.monotonic, rng=None,
                 fps: int = FPS) -> None:
        self._clock = clock
        self._rng = rng or random.Random()
        self._frame_s = 1.0 / fps

    def run(self, ctx) -> None:
        level, points, streak = 1, 0, 0
        while True:
            task, left, right = new_question(level, self._rng)
            total = TIME_S[level - 1]
            start = self._clock()
            choice, shown = None, None
            while True:
                remaining = total - (self._clock() - start)
                if remaining <= 0:
                    break
                frame = question_frame(level, points, task, left, right, remaining, total)
                if frame != shown:
                    ctx.display.show_cells(frame)
                    shown = frame
                button = ctx.wait_button(timeout=self._frame_s)
                if button in (BT5, BT6):
                    choice = left if button == BT5 else right
                    break
            if choice is None:
                verdict = "zeit"
            elif choice == task.answer:
                verdict = "richtig"
            else:
                verdict = "falsch"
            if verdict == "richtig":
                points += level
                streak += 1
                if streak >= UP_AFTER and level < LEVELS:
                    level, streak = level + 1, 0
            else:
                streak = 0
                level = max(1, level - 1)
            ctx.display.show_cells(answer_frame(level, points, task, verdict))
            until = self._clock() + SHOW_S
            while self._clock() < until:
                if ctx.wait_button(timeout=min(self._frame_s, until - self._clock())) in (BT5, BT6):
                    break
