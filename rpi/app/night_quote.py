# night_quote.py
# Zitat der Nacht: bereinigen und pruefen (dieselbe Pruefung wie QuoteCheck auf dem ESP,
# gemeinsame Testfaelle in tests/quote_vectors.json).
import logging
import re

from app import topics
from app.driver.display import text_layout

log = logging.getLogger(__name__)

MAX_CHARS = 96
# So antwortet write_to_ai, wenn auch der Rueckfall ohne Streaming nichts liefert: kein Zitat
EMPTY_ANSWER = "Leere Antwort"

_UMLAUTS = {
    "ä": "ae", "Ä": "Ae",
    "ö": "oe", "Ö": "Oe",
    "ü": "ue", "Ü": "Ue",
    "ß": "ss",
}
# Die erlaubten Zeichen stehen nur hier; beide Muster leiten sich davon ab.
_ALLOWED_CHARS = r"A-Za-z0-9\-./:+* "
_NOT_ALLOWED = re.compile(r"[^" + _ALLOWED_CHARS + r"\t\r\n]")
_ALLOWED_ONLY = re.compile(r"[" + _ALLOWED_CHARS + r"]+")


def clean_quote(text: str) -> str:
    """Umlaute ersetzen, Unerlaubtes entfernen, Leerraum zu einem Leerzeichen. Kuerzt nicht."""
    for char, replacement in _UMLAUTS.items():
        text = text.replace(char, replacement)
    text = _NOT_ALLOWED.sub("", text)
    return " ".join(text.split())


def quote_fits(text: str) -> bool:
    """1 bis 96 erlaubte Zeichen, und der Text passt in die vier Zeilen. Bereinigt nicht."""
    if not text or len(text) > MAX_CHARS:
        return False
    if not _ALLOWED_ONLY.fullmatch(text):
        return False
    return text_layout.wrap(text)[1]


MAX_ASKS = 3
DRAFTS = 6            # lokal: so viele brauchbare Entwuerfe, dann waehlt das Modell
MAX_DRAFT_ASKS = 10   # lokal: hoechstens so viele Fragen dafuer
# Im Stil der Wand; auch fuer REFLECTION. Alle erfuellen quote_fits.
EXAMPLES = (
    "Wer den Weg kennt ist ihn noch nicht gegangen.",
    "Stille ist die Antwort auf Fragen ohne Worte.",
    "Was du loslaesst kann dich nicht mehr halten.",
    "Ein Anfang braucht keinen Plan nur einen Schritt.",
)
EXAMPLES_TEXT = "Beispiele fuer den Stil:\n" + "\n".join("- " + e for e in EXAMPLES)
SYSTEM_PROMPT = (
    "Entwickle daraus den nächsten Gedanken. Höchstens 96 Zeichen, auf keinen Fall länger. "
    "Nur Buchstaben, Ziffern, Leerzeichen und Punkt, keine Umlaute. "
    "Antworte nur mit dem Gedanken.\n" + EXAMPLES_TEXT
)


def build_night_messages(topic: str, yesterday: str, earlier=()) -> list:
    user = "Thema: " + topic
    if earlier:
        user += ("\nFruehere Gedanken (waehle einen neuen Aspekt, wiederhole keinen):\n"
                 + "\n".join("- " + e for e in earlier))
    if yesterday:
        user += "\nGedanke von gestern: " + yesterday
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _is_error(answer) -> bool:
    return (not isinstance(answer, str) or answer.startswith("Fehler:")
            or answer.strip() == EMPTY_ANSWER)


def _choose(topic, drafts, earlier, ask) -> str:
    """Zweite Runde: das Modell waehlt den besten Entwurf; ohne brauchbare Wahl gilt der erste."""
    user = "Thema: " + topic
    if earlier:
        user += "\nFruehere Gedanken:\n" + "\n".join("- " + e for e in earlier)
    user += "\nEntwuerfe:\n" + "\n".join("%d: %s" % (n, d) for n, d in enumerate(drafts, 1))
    try:
        answer = ask([
            {"role": "system", "content": "Waehle den besten Entwurf, der keinen frueheren Gedanken "
                                          "wiederholt. Antworte nur mit seiner Nummer."},
            {"role": "user", "content": user},
        ])
    except Exception:
        log.exception("Auswahl gescheitert; der erste Entwurf gilt")
        return drafts[0]
    number = None if _is_error(answer) else re.search(r"\d+", answer)
    if number and 1 <= int(number.group()) <= len(drafts):
        return drafts[int(number.group()) - 1]
    return drafts[0]


def make_night_quote(yesterday: str, ask, config_dir=topics.CONFIG_DIR, drafts: int = 1,
                     max_asks: int = MAX_ASKS, time_left=lambda: True) -> tuple:
    """Fragt die KI nach dem Zitat der Nacht (hoechstens max_asks Antworten).

    Mit drafts > 1 sammelt der Pi so viele verschiedene Entwuerfe, und das Modell waehlt einen;
    sagt time_left() False, gilt, was bis dahin da ist.
    Gibt ("QUOTE", Text), ("ERROR", "ZU_LANG") oder ("ERROR", "KI") zurueck. Ein Fehler der
    KI ("Fehler..." oder "Leere Antwort" von write_to_ai) beendet die Fragen sofort; schon
    gesammelte Entwuerfe gelten trotzdem.
    .thema_zuletzt und .gedanken_zuletzt werden nur nach einem gelungenen Zitat geschrieben;
    scheitert das Schreiben, gilt das Zitat trotzdem (eine nur lesbare SD-Karte soll nicht jede
    Nacht scheitern lassen).
    """
    topic = topics.read_daily(config_dir)
    thoughts = topics.read_thoughts(config_dir)
    if topic != topics.read_last_daily(config_dir):
        yesterday, thoughts = "", []
    messages = build_night_messages(topic, yesterday, [t for t in thoughts if t != yesterday])
    found, failed = [], False
    for number in range(max_asks):
        if number and not time_left():
            break
        try:
            answer = ask(messages)
        except Exception:
            log.exception("Frage an die KI gescheitert")
            failed = True
            break
        if _is_error(answer):
            failed = True
            break
        text = clean_quote(answer)
        if quote_fits(text) and text not in found:
            found.append(text)
            if len(found) >= drafts:
                break
    if not found:
        return ("ERROR", "KI" if failed else "ZU_LANG")
    quote = found[0]
    if len(found) > 1 and not failed and time_left():
        quote = _choose(topic, found, thoughts, ask)
    try:
        topics.save_last_daily(config_dir, topic)
        topics.save_thoughts(config_dir, thoughts + [quote])
    except OSError:
        log.exception("%s oder %s nicht geschrieben; das Zitat gilt trotzdem",
                      topics.LAST_DAILY_FILE, topics.THOUGHTS_FILE)
    return ("QUOTE", quote)
