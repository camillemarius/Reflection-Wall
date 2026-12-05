# applications/reflection_app.py
# Reflection von Hand: der erste Gedanke kommt nur vom Thema, jeder weitere baut auf dem vorherigen auf.
# Die Kette liegt nur in einer lokalen Variable von run: beim Verlassen ist alles vergessen.
# Nichts wird gespeichert (weder FRAM noch Tageskette noch Datenbank).
# Die KI waehlt ZITAT_KI (quote_ai). Waehrend sie rechnet, zaehlt die Wand Sekunden und Tokens.
import logging
import random
import threading
import time
from typing import Callable

from app.gedankenketten import examples_text
from app.night_quote import MOVES, STYLE, is_safe
from app.topics import CONFIG_DIR, read_hand
from app.ui.app_host import StopApp
from app.ui.buttons import BT5
from app.ui.short_answer import SHORT_RULE, ask_short

log = logging.getLogger(__name__)

UPDATE_S = 0.5   # so oft aendert sich die Anzeige beim Rechnen (I2C)
RESULT_S = 2.5   # so lange steht die Bilanz


def build_reflection_messages(topic: str, previous):
    system = (SHORT_RULE + " Du hilfst beim Nachdenken: Gib genau einen kurzen Gedanken zum Thema, "
              "keine Frage und keine Aufzaehlung. " + STYLE + "\n"
              + examples_text(topic, random.randrange(1000)))
    user = "Thema: " + topic
    if previous:
        user += "\nVorheriger Gedanke: " + previous + "\nGib den naechsten Gedanken, der darauf aufbaut. " + random.choice(MOVES)
    else:
        user += "\nGib den ersten Gedanken zu diesem Thema."
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class _Work:
    """Stand einer Rechnung: der Arbeits-Thread schreibt, die Anzeige liest."""

    def __init__(self) -> None:
        self.cancel = threading.Event()
        self.tokens = 0
        self.seconds = 0.0
        self._before = 0  # Tokens frueherer Antworten (ask_short fragt bei Ueberlaenge noch einmal)

    def progress(self, tokens, seconds) -> None:
        self.tokens = self._before + tokens
        if seconds is not None:
            self._before = self.tokens
            self.seconds += seconds


class ReflectionApp:
    name = "REFLECTION"
    hint = "BT5 NEUER GEDANKE"

    def __init__(self, ask=None, config_dir=CONFIG_DIR, load=None, free_ram=None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        """ask(messages, progress=, cancel=) und load(cancel) ersetzen quote_ai (Tests);
        free_ram gibt vor dem Laden das Whisper-Modell des Chats frei."""
        self._ask = ask
        self._load = load
        self._config_dir = config_dir
        self._free_ram = free_ram
        self._clock = clock

    def _ask_ai(self, work: _Work, topic: str, previous) -> str:
        ask = self._ask
        if ask is None:
            from app.driver.chatbot.quote_ai import ask
        messages = build_reflection_messages(topic, previous)

        def once():
            if work.cancel.is_set():
                raise RuntimeError("abgebrochen")
            return ask(messages, progress=work.progress, cancel=work.cancel)

        answer = ask_short(once)
        for _ in range(2):
            if is_safe(answer):
                break
            log.warning("Gedanke verworfen, die KI denkt noch einmal")
            answer = ask_short(once)
        if not is_safe(answer):
            raise RuntimeError("kein geeigneter Gedanke")
        if not answer.strip() or answer.startswith("Fehler:") or answer.strip() == "Leere Antwort":
            raise RuntimeError(answer.strip() or "leere Antwort")
        return answer

    def _loader(self):
        """Laedt das Modell; None bei Groq, dort gibt es nichts zu laden."""
        if self._load is not None:
            return self._load
        from app.driver.chatbot import quote_ai
        return quote_ai.load if quote_ai.is_local() else None

    def _prepare(self, work: _Work, load) -> None:
        if self._free_ram is not None:
            self._free_ram()
        load(work.cancel)

    def _run_live(self, ctx, lines, fn, *args):
        """fn(work, ...) im Hintergrund; lines(sekunden, work) zeigt den Stand. BT4 bricht ab."""
        work = _Work()
        start = self._clock()
        last = [0]

        def tick() -> None:
            step = int((self._clock() - start) / UPDATE_S)
            if step != last[0]:
                last[0] = step
                ctx.display.show_lines(lines(step, int(step * UPDATE_S), work))

        ctx.display.show_lines(lines(0, 0, work))
        try:
            return ctx.run_blocking(fn, work, *args, tick=tick), work
        except BaseException:
            work.cancel.set()  # auch mitten im Rechnen: Ollama hoert auf
            raise

    @staticmethod
    def _loading_lines(step, seconds, work):
        return ["KI WIRD GELADEN", "ZEIT%11d S" % seconds, "", "BT4 ABBRUCH"]

    @staticmethod
    def _thinking_lines(step, seconds, work):
        return ["DENKE" + "." * (step % 3 + 1), "ZEIT%11d S" % seconds,
                "TOKENS%11d" % work.tokens, "BT4 ABBRUCH"]

    @staticmethod
    def _wait_for(ctx, button: int) -> None:
        while ctx.wait_button() != button:
            pass

    def run(self, ctx) -> None:
        topic = read_hand(self._config_dir)
        previous = None
        load = self._loader()
        if load is not None:
            self._retry(ctx, self._loading_lines, self._prepare, load)
        ctx.display.show_lines(["REFLECTION", "BT5 NEUER GEDANKE"])
        while True:
            self._wait_for(ctx, BT5)
            previous, work = self._retry(ctx, self._thinking_lines, self._ask_ai, topic, previous)
            if work.tokens and work.seconds:
                ctx.display.show_lines(["%d TOKENS IN %d S" % (work.tokens, round(work.seconds))])
                ctx.wait_button(timeout=RESULT_S)
            ctx.show_pages(previous)

    def _retry(self, ctx, lines, fn, *args):
        while True:
            try:
                return self._run_live(ctx, lines, fn, *args)
            except StopApp:
                raise
            except Exception:
                log.exception("KI-Anfrage fehlgeschlagen")
            ctx.display.show_lines(["KI NICHT ERREICHBAR", "BT5 NOCH EINMAL"])
            self._wait_for(ctx, BT5)
