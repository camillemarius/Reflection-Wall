# ui/shell.py
# Bildschirmfolge: Hauptmenue mit Gruppen (Untermenues), eine Anwendung zur Zeit.
# Bedienung ueberall gleich: BT6 weiter, BT5 waehlen, BT4 zurueck.
# Beim Start einer Anwendung zeigt die Wand kurz ihren Namen und die Tasten (hint); eine Taste
# ueberspringt das. Bleibt das Menue ATTRACT_S lang unberuehrt, laeuft ein Ruhebild (attract),
# bis jemand eine Taste drueckt.
import threading
import time
from typing import Callable, Optional, Sequence

from app.driver.display.segments import center
from app.ui.app_host import App, AppContext, StopSignal, run_app
from app.ui.buttons import BT4, BT5, BT6
from app.ui.menu import Menu

SETTINGS_NAME = "EINSTELLUNGEN"
POLL_S = 0.05
INTRO_S = 2.0
ATTRACT_S = 90.0
_BACK = -1
_STOPPED = -2
_ATTRACT = -3


class Group:
    """Ein Menuepunkt mit Untermenue."""

    def __init__(self, name: str, apps: Sequence) -> None:
        self.name = name
        self.apps = list(apps)


def flatten(items) -> list:
    out = []
    for item in items:
        out.extend(flatten(item.apps) if isinstance(item, Group) else [item])
    return out


class Shell:
    def __init__(self, display, buttons, apps: Sequence, settings: Sequence[App],
                 activity, stop_event: StopSignal,
                 display_released: Optional[threading.Event] = None,
                 start_app: Optional[str] = None, attract: Optional[App] = None,
                 clock: Callable[[], float] = time.monotonic,
                 attract_s: float = ATTRACT_S) -> None:
        self._display = display
        # Name eines Menuepunkts, der beim Start einmal sofort laeuft (START_APP in .env);
        # danach, oder bei einem unbekannten Namen, gilt das Menue wie immer.
        self._start_app = (start_app or "").strip().upper() or None
        self._buttons = buttons
        self._apps = list(apps)
        self._settings = list(settings)
        self._activity = activity
        self._stop = stop_event
        self._attract = attract
        self._clock = clock
        self._attract_s = attract_s
        self._ctx = AppContext(display, buttons, activity, stop_event)
        # Gesetzt, sobald die Bildschirmfolge die Anzeige nicht mehr anfasst. Im Wand-Modus
        # kommt es von main(): der LinkDispatcher wartet darauf vor dem OK auf SHUTDOWN.
        if display_released is None:
            display_released = threading.Event()
        self.display_released = display_released

    def run(self) -> str:
        try:
            return self._run()
        finally:
            self.display_released.set()

    def _reason(self) -> str:
        return self._stop.reason or "shutdown"

    def _choose(self, menu: Menu, allow_back: bool) -> int:
        """Index des gewaehlten Punktes, _BACK, _STOPPED oder _ATTRACT (lange keine Taste)."""
        self._display.show_lines(menu.lines())
        since = self._clock()
        while True:
            if self._stop.is_set():
                return _STOPPED
            button = self._buttons.get(POLL_S)
            if button is None:
                if self._attract is not None and self._clock() - since >= self._attract_s:
                    return _ATTRACT
                continue
            since = self._clock()
            self._activity.touch()
            if button == BT6:
                menu.down()
                self._display.show_lines(menu.lines())
            elif button == BT5:
                return menu.selected
            elif button == BT4 and allow_back:
                return _BACK

    def _intro(self, app) -> bool:
        """Name und Tasten der Anwendung, kurz; False, wenn BT4 den Start abbricht."""
        hint = getattr(app, "hint", None)
        if not hint:
            return True
        lines = [center(app.name), "", center(hint), center("BT4 ZURUECK")]
        self._display.show_lines(lines)
        end = self._clock() + INTRO_S
        while self._clock() < end:
            if self._stop.is_set():
                return True  # die Anwendung sieht das Stoppsignal selbst
            button = self._buttons.get(POLL_S)
            if button is not None:
                self._activity.touch()
                return button != BT4
        return True

    def _launch(self, app: App) -> Optional[str]:
        """Startet app; gibt den Stoppgrund zurueck, wenn die Bildschirmfolge enden soll."""
        self._buttons.drain()
        if not self._intro(app):
            return None
        result = run_app(app, self._ctx)
        if result in ("shutdown", "idle"):
            return result
        return None

    def _menu(self, items: list, allow_back: bool, selected: int = 0) -> Optional[str]:
        """Ein Menue (Haupt- oder Untermenue); gibt einen Stoppgrund zurueck oder None (BT4)."""
        menu = Menu([item.name for item in items])
        menu.select(selected)
        while True:
            choice = self._choose(menu, allow_back)
            if choice == _STOPPED:
                return self._reason()
            if choice == _BACK:
                return None
            if choice == _ATTRACT:
                reason = self._launch(self._attract)
                if reason:
                    return reason
                continue
            item = items[choice]
            reason = (self._menu(item.apps, allow_back=True) if isinstance(item, Group)
                      else self._launch(item))
            if reason:
                return reason

    def _run(self) -> str:
        items = self._apps + [Group(SETTINGS_NAME, self._settings)]
        selected = 0
        for index, item in enumerate(self._apps):
            app = next((a for a in flatten([item]) if a.name == self._start_app), None)
            if app is not None:
                selected = index  # danach zeigt das Menue auf seinen Punkt (oder seine Gruppe)
                reason = self._launch(app)
                if reason:
                    return reason
                break
        reason = self._menu(items, allow_back=False, selected=selected)
        return reason or self._reason()
