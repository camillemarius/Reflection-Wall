import threading
import time
import unittest

from app.ui.activity import Activity
from app.ui.app_host import StopSignal
from app.ui.attract import AttractApp
from app.ui.buttons import BT4, BT5, BT6, QueueButtons
from app.ui.shell import Group, Shell


class FakeDisplay:
    def __init__(self):
        self.calls = []

    @property
    def last(self):
        return self.calls[-1] if self.calls else None

    def show_lines(self, lines, dots_own_cell=False):
        self.calls.append(list(lines))

    def show_cells(self, cells):
        self.calls.append(["cells"])


class FakeApp:
    def __init__(self, name, hint=None):
        self.name, self.started = name, 0
        if hint is not None:
            self.hint = hint

    def run(self, ctx):
        self.started += 1
        ctx.wait_button(None)


def drive(display, buttons, stop, steps, timeout=3.0):
    """Je Schritt: warten, bis ein Text auf der Anzeige steht, dann die Taste druecken."""
    def work():
        for text, button in steps:
            end = time.monotonic() + timeout
            while not (display.last and any(text in line for line in display.last)):
                if time.monotonic() > end:
                    stop.set("shutdown")
                    return
                time.sleep(0.005)
            if button is not None:
                buttons.put(button)
        time.sleep(0.05)
        stop.set("shutdown")
    threading.Thread(target=work, daemon=True).start()


class GroupTest(unittest.TestCase):
    def test_group_opens_a_submenu_and_bt4_goes_back(self):
        tanz = FakeApp("TANZ")
        display, buttons, stop = FakeDisplay(), QueueButtons(), StopSignal()
        shell = Shell(display, buttons, [Group("MUSIK", [tanz]), FakeApp("UHR")], [], Activity(), stop)
        drive(display, buttons, stop, [("> MUSIK", BT5), ("> TANZ", BT5), ("", BT4),
                                       ("> TANZ", BT4), ("> MUSIK", None)])
        self.assertEqual(shell.run(), "shutdown")
        self.assertEqual(tanz.started, 1)

    def test_intro_shows_name_and_keys_and_bt4_cancels(self):
        app = FakeApp("TANZ", hint="BT5 NEU")
        display, buttons, stop = FakeDisplay(), QueueButtons(), StopSignal()
        shell = Shell(display, buttons, [app], [], Activity(), stop)
        drive(display, buttons, stop, [("> TANZ", BT5), ("BT5 NEU", BT4), ("> TANZ", None)])
        self.assertEqual(shell.run(), "shutdown")
        self.assertEqual(app.started, 0)  # BT4 in der Hilfe: nicht gestartet
        intro = next(c for c in display.calls if any("BT5 NEU" in line for line in c))
        self.assertIn("TANZ", intro[0])
        self.assertIn("BT4 ZURUECK", intro[3])

    def test_untouched_menu_starts_the_idle_screen_and_a_key_returns(self):
        clock = [0.0]
        uhr = FakeApp("UHR")

        class Idle:
            name = "RUHE"

            def __init__(self):
                self.started = 0

            def run(self, ctx):
                self.started += 1
                ctx.wait_button(None)
        idle = Idle()
        display, buttons, stop = FakeDisplay(), QueueButtons(), StopSignal()

        def tick():
            clock[0] += 1.0  # jede Abfrage eine Sekunde: das Ruhebild kommt schnell
            return clock[0]
        shell = Shell(display, buttons, [uhr], [], Activity(), stop, attract=idle, clock=tick,
                      attract_s=5.0)
        def work():
            end = time.monotonic() + 3
            while not idle.started and time.monotonic() < end:
                time.sleep(0.005)
            buttons.put(BT4)
            time.sleep(0.1)
            stop.set("shutdown")
        threading.Thread(target=work, daemon=True).start()
        self.assertEqual(shell.run(), "shutdown")
        self.assertGreaterEqual(idle.started, 1)
        self.assertEqual(uhr.started, 0)


class AttractTest(unittest.TestCase):
    def test_alternates_apps_and_any_key_returns(self):
        from app.ui.app_host import AppContext, run_app
        clock = [0.0]
        shown = []

        class Show:
            def __init__(self, name):
                self.name = name

            def run(self, ctx):
                shown.append(self.name)
                while True:
                    ctx.wait_button(1.0)

        class Buttons:
            def __init__(self):
                self.calls = 0

            def get(self, timeout):
                self.calls += 1
                clock[0] += timeout or 0
                return BT6 if clock[0] > 150 else None

            def drain(self):
                pass
        attract = AttractApp([Show("UHR"), Show("AUGEN")], clock=lambda: clock[0], switch_s=60)
        ctx = AppContext(FakeDisplay(), Buttons(), Activity(), StopSignal())
        self.assertEqual(run_app(attract, ctx), "back")
        self.assertEqual(shown, ["UHR", "AUGEN", "UHR"])


if __name__ == "__main__":
    unittest.main()
