import datetime
import tempfile
import unittest
from pathlib import Path

from app import topics
from app.applications.archive_app import ArchiveApp, header_lines
from app.ui.activity import Activity
from app.ui.app_host import AppContext, StopSignal, run_app
from app.ui.buttons import BT4, BT5, BT6


class FakeDisplay:
    def __init__(self):
        self.lines = []

    def show_lines(self, lines, dots_own_cell=False):
        self.lines.append(list(lines))


class Buttons:
    """Spielt eine Liste ab: None = keine Taste bei dieser Abfrage; danach BT4."""

    def __init__(self, script):
        self.script = list(script)

    def get(self, timeout):
        return self.script.pop(0) if self.script else BT4

    def drain(self):
        pass


HEADER_POLLS = 40  # 2 s Kopf bei 0,05 s je Abfrage


class ArchiveAppTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_app(self, script):
        display = FakeDisplay()
        ctx = AppContext(display, Buttons(script), Activity(), StopSignal())
        return run_app(ArchiveApp(config_dir=self.dir), ctx), display

    def add(self, day, topic, text):
        topics.append_archive(self.dir, datetime.date(2026, 12, day), topic, text)

    def test_empty(self):
        result, display = self.run_app([BT4])
        self.assertEqual(result, "back")
        self.assertEqual(display.lines[-1], ["NOCH KEINE GEDANKEN", "BT4 ZURUECK"])

    def test_header_then_newest_thought(self):
        self.add(4, "Mut", "Alt")
        self.add(5, "Was ist der Sinn des Lebens", "Neu")
        result, display = self.run_app([None] * HEADER_POLLS + [None, BT4])
        self.assertEqual(result, "back")
        self.assertEqual(display.lines[0],
                         ["GEDANKE 1/2", "5.12.2026", "WAS IST DER SINN DES", "LEBENS"])
        self.assertEqual(display.lines[1][0].strip(), "NEU")

    def test_bt5_goes_back_in_time_bt6_forward_and_it_wraps(self):
        for day, text in ((3, "Eins"), (4, "Zwei"), (5, "Drei")):
            self.add(day, "Mut", text)
        result, display = self.run_app([BT5, BT5, BT5, BT6])
        heads = [lines[0] for lines in display.lines if lines[0].startswith("GEDANKE")]
        self.assertEqual(heads, ["GEDANKE 1/3", "GEDANKE 2/3", "GEDANKE 3/3", "GEDANKE 1/3",
                                 "GEDANKE 3/3"])

    def test_old_thoughts_without_date(self):
        lines = header_lines(1, 1, {"datum": None, "thema": "", "gedanke": "X"})
        self.assertEqual(lines, ["GEDANKE 1/1", "FRUEHER", "", ""])


if __name__ == "__main__":
    unittest.main()
