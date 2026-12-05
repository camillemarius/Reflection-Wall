# topics.py
# Themendateien: thema.txt (taeglich) und thema_hand.txt (von Hand). Ein Thema ist eine Zeile, hoechstens 120 Zeichen.
import datetime
import json
import os
import tempfile
from pathlib import Path

DEFAULT_TOPIC = "Was ist der Sinn des Lebens"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
MAX_LENGTH = 120
DAILY_FILE = "thema.txt"
HAND_FILE = "thema_hand.txt"
LAST_DAILY_FILE = ".thema_zuletzt"
THOUGHTS_FILE = ".gedanken_zuletzt"  # die letzten Zitate der Nacht, das neueste zuletzt
MAX_THOUGHTS = 10
ARCHIVE_FILE = "gedanken_archiv.jsonl"  # jeder Gedanke der Nacht, eine JSON-Zeile, der neueste zuletzt


def clean(text: str) -> str:
    """Eine Zeile, Leerraum zusammengefasst, hoechstens 120 Zeichen."""
    return " ".join(str(text).split())[:MAX_LENGTH].rstrip()


def _read(config_dir, name: str) -> str:
    try:
        return clean((Path(config_dir) / name).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return ""


def read_daily_file(config_dir=CONFIG_DIR) -> str:
    """Inhalt von thema.txt ohne Ersatzangabe ("" wenn leer oder fehlend)."""
    return _read(config_dir, DAILY_FILE)


def read_hand_file(config_dir=CONFIG_DIR) -> str:
    """Inhalt von thema_hand.txt ohne Ersatzangabe ("" wenn leer oder fehlend)."""
    return _read(config_dir, HAND_FILE)


def read_daily(config_dir=CONFIG_DIR) -> str:
    return _read(config_dir, DAILY_FILE) or DEFAULT_TOPIC


def read_hand(config_dir=CONFIG_DIR) -> str:
    return _read(config_dir, HAND_FILE) or read_daily(config_dir)


def _write(directory: Path, name: str, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text + "\n" if text else "")
        os.replace(tmp, directory / name)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save(config_dir, daily: str, hand: str) -> None:
    directory = Path(config_dir)
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory, DAILY_FILE, clean(daily))
    _write(directory, HAND_FILE, clean(hand))


def read_last_daily(config_dir=CONFIG_DIR) -> str:
    """Das Thema, zu dem zuletzt ein Zitat der Nacht gelang ("" wenn leer oder fehlend)."""
    return _read(config_dir, LAST_DAILY_FILE)


def save_last_daily(config_dir, topic: str) -> None:
    directory = Path(config_dir)
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory, LAST_DAILY_FILE, clean(topic))


def read_thoughts(config_dir=CONFIG_DIR) -> list:
    """Die letzten Zitate der Nacht, das neueste zuletzt ([] wenn leer oder fehlend)."""
    try:
        text = (Path(config_dir) / THOUGHTS_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return [line for line in map(clean, text.splitlines()) if line][-MAX_THOUGHTS:]


def save_thoughts(config_dir, thoughts) -> None:
    directory = Path(config_dir)
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory, THOUGHTS_FILE, "\n".join(thoughts[-MAX_THOUGHTS:]))


def append_archive(config_dir, day: datetime.date, topic: str, thought: str) -> None:
    """Haengt einen Gedanken der Nacht an das Archiv an (Datum, Thema, Text)."""
    directory = Path(config_dir)
    directory.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"datum": day.isoformat(), "thema": clean(topic), "gedanke": clean(thought)},
                      ensure_ascii=False)
    with open(directory / ARCHIVE_FILE, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def read_archive(config_dir=CONFIG_DIR) -> list:
    """Alle Gedanken, der neueste zuletzt: dicts mit datum (date oder None), thema, gedanke.

    Fehlt das Archiv noch, gelten die letzten Gedanken aus .gedanken_zuletzt (ohne Datum).
    Kaputte Zeilen (etwa nach einem Stromausfall mitten im Schreiben) werden uebersprungen.
    """
    try:
        text = (Path(config_dir) / ARCHIVE_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return [{"datum": None, "thema": "", "gedanke": t} for t in read_thoughts(config_dir)]
    except (OSError, UnicodeDecodeError):
        return []
    entries = []
    for raw in text.splitlines():
        try:
            item = json.loads(raw)
            thought = clean(item["gedanke"])
            day = datetime.date.fromisoformat(item["datum"]) if item.get("datum") else None
        except (ValueError, KeyError, TypeError):
            continue
        if thought:
            entries.append({"datum": day, "thema": clean(item.get("thema") or ""),
                            "gedanke": thought})
    return entries
