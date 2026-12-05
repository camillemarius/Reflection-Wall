# ui/attract.py
# Ruhebild: laeuft, wenn das Menue lange niemand beruehrt. Die Anwendungen wechseln sich ab
# (etwa Uhr und Augen); jede Taste fuehrt zurueck ins Menue. Der Wechsel selbst zaehlt nicht
# als Aktivitaet, damit das automatische Aus weiter greift.
import time
from typing import Callable, Sequence

from app.ui.app_host import AppContext, StopApp, run_app

SWITCH_S = 60.0


class _AttractButtons:
    """Gibt keine Tasten weiter: eine Taste oder das Ende der Zeit beenden die Anwendung."""

    def __init__(self, buttons, activity, deadline, clock):
        self._buttons, self._activity = buttons, activity
        self._deadline, self._clock = deadline, clock
        self.pressed = False

    def get(self, timeout):
        wait = max(0.0, min(timeout if timeout is not None else 1e9, self._deadline - self._clock()))
        button = self._buttons.get(wait)
        if button is not None:
            self.pressed = True
            self._activity.touch()
            raise StopApp("back")
        if self._clock() >= self._deadline:
            raise StopApp("back")
        return None

    def drain(self):
        self._buttons.drain()


class AttractApp:
    name = "RUHEBILD"

    def __init__(self, apps: Sequence, clock: Callable[[], float] = time.monotonic,
                 switch_s: float = SWITCH_S) -> None:
        self._apps = list(apps)
        self._clock = clock
        self._switch_s = switch_s

    def run(self, ctx) -> None:
        index = 0
        while True:
            proxy = _AttractButtons(ctx.buttons, ctx.activity, self._clock() + self._switch_s,
                                    self._clock)
            sub = AppContext(ctx.display, proxy, ctx.activity, ctx.stop_event,
                             radar=ctx.radar, config_dir=ctx.config_dir)
            result = run_app(self._apps[index % len(self._apps)], sub)
            if result in ("shutdown", "idle"):
                raise StopApp(result)
            if proxy.pressed:
                return  # zurueck ins Menue
            index += 1
