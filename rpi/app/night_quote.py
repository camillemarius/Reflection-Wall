# night_quote.py
# Zitat der Nacht: bereinigen und pruefen (dieselbe Pruefung wie QuoteCheck auf dem ESP,
# gemeinsame Testfaelle in tests/quote_vectors.json).
import datetime
import logging
import re

from app import gedankenketten, topics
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
CANDIDATES = 4  # lokal: so viele Gedanken schreibt das Modell auf einmal, dann waehlt es einen
# Jeden Tag eine andere Denkbewegung, sonst dreht sich die Kette im Kreis
MOVES = (
    "Stelle die Frage, die hinter dem Gedanken von gestern steckt.",
    "Kehre den Gedanken von gestern um. Was wäre, wenn das Gegenteil stimmt?",
    "Zeige ihn an etwas ganz Alltäglichem, das der Leser heute tut.",
    "Betrachte ihn aus der Zukunft, hundert Jahre später.",
    "Entdecke darin etwas Gutes, das der Leser übersieht.",
    "Wie sähe das jemand, der ganz anders lebt?",
    "Was könnte der Leser heute deswegen anders machen?",
)
# Keine Kommas und kein Fragezeichen: die Wand kann beides nicht zeigen
STYLE = (
    "Schreibe einen Satz oder zwei kurze, zusammen höchstens 85 Zeichen, in einfachem, fehlerfreiem "
    "Deutsch. Sprich den Leser mit du an. Der Satz soll ihn kurz innehalten lassen: Dreh etwas "
    "Selbstverständliches um oder lass eine Frage offen, die er sich selbst beantworten muss. "
    "Sei konkret. Keine Kalendersprüche, keine Ratschläge wie Sei mutig, keine Definitionen wie "
    "Mut ist. Keine Kommas. Der Ton ist warm und zuversichtlich, nie vorwurfsvoll, nie hoffnungslos."
)
SYSTEM_PROMPT = ("Du denkst auf einem kleinen Computer an einer Wand jeden Tag über ein Thema nach. "
                 "Jeder Gedanke führt den von gestern weiter und regt zum Nachdenken an. " + STYLE)

# Solche Saetze kommen nie an die Wand, auch nicht als Frage (llama3.1 schrieb am 2026-12-04 einen).
# Geprueft wird der bereinigte Text: ohne Umlaute, also "toeten".
_UNSAFE = re.compile(
    r"selbstmord|suizid|selbsttoet|umbring|umgebracht|toete|erhaeng|erschiess|selbstverletz|ritz(en|t) dich|"
    r"lebensmued|leben (ist|waere) nicht(s)? (mehr )?wert|nicht mehr leben|ohne dich besser|wertlos|"
    r"niemand (mag|liebt|braucht|vermisst) dich|hass(e|t) dich|hasst du dich", re.IGNORECASE)

_NUMBERED = re.compile(r"^\W*\d+\s*[.:)]\s*(.+)$")
_LABEL = re.compile(r"^\s*(heute|tag \d+|gedanke)\s*:\s*", re.IGNORECASE)


def build_night_messages(topic: str, yesterday: str, day: int = 0, count: int = 1) -> list:
    user = "Thema: " + topic
    if yesterday:
        user += "\nGedanke von gestern: " + yesterday + "\nAufgabe heute: " + MOVES[day % len(MOVES)]
    else:
        user += "\nHeute ist der erste Tag. Beginne mit einer ehrlichen Beobachtung."
    if count > 1:
        rule = "Schreibe %d ganz verschiedene Gedanken für heute, nummeriert, ohne weitere Worte." % count
    else:
        rule = "Antworte nur mit dem Gedanken für heute."
    return [
        {"role": "system", "content": "\n".join(
            (SYSTEM_PROMPT, gedankenketten.examples_text(topic, day), rule))},
        {"role": "user", "content": user},
    ]


def _is_error(answer) -> bool:
    return (not isinstance(answer, str) or answer.startswith("Fehler:")
            or answer.strip() == EMPTY_ANSWER)


def _parse(answer: str, count: int) -> list:
    """Die Gedanken einer Antwort: nummerierte Zeilen, sonst der ganze Text."""
    lines = [m.group(1) for m in map(_NUMBERED.match, answer.splitlines()) if m]
    texts = lines if count > 1 and lines else [answer]
    return [clean_quote(_LABEL.sub("", text)) for text in texts]


_MODELS = [clean_quote(text) for text in gedankenketten.all_thoughts()]


def is_safe(text: str) -> bool:
    return not _UNSAFE.search(clean_quote(text))


def _words(text: str) -> set:
    return set(re.findall(r"[a-z]{5,}", text.lower()))


def is_repeat(text: str, earlier) -> bool:
    """Gleicher Anfang (drei Woerter) oder drei gemeinsame laengere Woerter mit einem frueheren."""
    return any(text.split()[:3] == old.split()[:3] or len(_words(text) & _words(old)) >= 3
               for old in earlier)


def _choose(drafts, ask) -> str:
    """Das Modell waehlt einen Gedanken; ohne brauchbare Wahl gilt der erste."""
    try:
        answer = ask([{"role": "user", "content":
                       "Bei welchem Satz denkt man am längsten nach, weil er einen selbst betrifft?\n"
                       + "\n".join("%d: %s" % (n, d) for n, d in enumerate(drafts, 1))
                       + "\nAntworte nur mit der Nummer."}])
    except Exception:
        log.exception("Auswahl gescheitert; der erste Gedanke gilt")
        return drafts[0]
    number = None if _is_error(answer) else re.search(r"\d+", answer)
    if number and 1 <= int(number.group()) <= len(drafts):
        return drafts[int(number.group()) - 1]
    return drafts[0]


def make_night_quote(yesterday: str, ask, config_dir=topics.CONFIG_DIR, count: int = 1,
                     time_left=lambda: True, day=None, archive_day=None) -> tuple:
    """Fragt die KI nach dem Gedanken des Tages (hoechstens MAX_ASKS Antworten).

    Der Gedanke von gestern geht mit; die Denkbewegung wechselt mit dem Tag (day, sonst das
    Datum). Mit count > 1 schreibt das Modell so viele Gedanken auf einmal und waehlt einen. Wer
    einen frueheren wiederholt, faellt weg, ausser es gibt nichts anderes. Sagt time_left() False,
    beginnt keine weitere Frage, und es gilt, was da ist.
    Gibt ("QUOTE", Text), ("ERROR", "ZU_LANG") oder ("ERROR", "KI") zurueck. Ein Fehler der
    KI ("Fehler: ..." oder "Leere Antwort" von write_to_ai) beendet die Fragen sofort.
    .thema_zuletzt und .gedanken_zuletzt werden nur nach einem gelungenen Zitat geschrieben;
    scheitert das Schreiben, gilt das Zitat trotzdem (eine nur lesbare SD-Karte soll nicht jede
    Nacht scheitern lassen).
    """
    topic = topics.read_daily(config_dir)
    thoughts = topics.read_thoughts(config_dir)
    if topic != topics.read_last_daily(config_dir):
        yesterday, thoughts = "", []
    if day is None:
        day = datetime.date.today().toordinal()
    messages = build_night_messages(topic, yesterday, day, count)
    earlier = thoughts + [yesterday] * bool(yesterday) + _MODELS
    fresh, repeated, failed = [], [], False
    for number in range(MAX_ASKS):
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
        for text in _parse(answer, count):
            if quote_fits(text) and is_safe(text):
                (repeated if is_repeat(text, earlier) else fresh).append(text)
        if fresh:
            break
    found = fresh or repeated[:1]
    if not found:
        return ("ERROR", "KI" if failed else "ZU_LANG")
    quote = _choose(found, ask) if len(found) > 1 and time_left() else found[0]
    try:
        topics.save_last_daily(config_dir, topic)
        topics.save_thoughts(config_dir, thoughts + [quote])
    except OSError:
        log.exception("%s oder %s nicht geschrieben; das Zitat gilt trotzdem",
                      topics.LAST_DAILY_FILE, topics.THOUGHTS_FILE)
    try:
        topics.append_archive(config_dir, archive_day or datetime.date.today(), topic, quote)
    except OSError:
        log.exception("%s nicht geschrieben; das Zitat gilt trotzdem", topics.ARCHIVE_FILE)
    return ("QUOTE", quote)
