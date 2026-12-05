# applications/archive_app.py
# GEDANKEN: blaettert durch das Archiv der Gedanken der Nacht (topics.ARCHIVE_FILE), der neueste
# zuerst. Zu jedem Gedanken zeigt die Wand kurz Nummer, Datum und Thema, dann den Gedanken.
# BT5 geht einen Tag zurueck (aelter), BT6 einen vor (neuer); nach dem aeltesten kommt wieder
# der neueste. BT4 fuehrt ins Menue. So sieht man, wie die Kette von Tag zu Tag gewachsen ist.
from app import topics
from app.driver.display.cells import normalize
from app.driver.display.text_layout import CHARS_PER_ROW, wrap
from app.ui.app_host import DEFAULT_CONFIG_DIR
from app.ui.buttons import BT5, BT6

HEADER_S = 2.0


def _date(day) -> str:
    return f"{day.day}.{day.month}.{day.year}" if day else "FRUEHER"


def header_lines(number: int, total: int, entry: dict) -> list:
    """Kopf: GEDANKE 3/12, Datum, Thema auf hoechstens zwei Zeilen."""
    rows, _ = wrap(normalize(entry["thema"]))
    topic = [row.rstrip() for row in rows if row.strip()][:2]
    lines = [f"GEDANKE {number}/{total}", _date(entry["datum"])] + topic
    return [line[:CHARS_PER_ROW] for line in lines] + [""] * (4 - len(lines))


class ArchiveApp:
    name = "GEDANKEN"
    hint = "BT5 AELTER BT6 NEUER"

    def __init__(self, config_dir=DEFAULT_CONFIG_DIR) -> None:
        self._config_dir = config_dir

    def run(self, ctx) -> None:
        entries = list(reversed(topics.read_archive(self._config_dir)))
        if not entries:
            ctx.display.show_lines(["NOCH KEINE GEDANKEN", "BT4 ZURUECK"])
            while True:
                ctx.wait_button()
        index = 0
        while True:
            entry = entries[index]
            ctx.display.show_lines(header_lines(index + 1, len(entries), entry))
            button = ctx.wait_button(timeout=HEADER_S)
            if button is None:
                ctx.show_pages(entry["gedanke"])
                button = ctx.wait_button()
                while button not in (BT5, BT6):
                    button = ctx.wait_button()
            if button == BT5:
                index = (index + 1) % len(entries)
            elif button == BT6:
                index = (index - 1) % len(entries)
