# driver/chatbot/localAPI.py
# KI auf dem Pi (Ollama): Zitat der Nacht und REFLECTION. Gleiche Schnittstelle wie groqAPI.write_to_ai,
# dazu Fortschritt und Abbrechen. Nur Standardbibliothek; beim Import geht nichts ins Netz.
import http.client
import json
import logging
import os
import socket
import threading
import time

log = logging.getLogger(__name__)

HOST, PORT = "127.0.0.1", 11434
DEFAULT_MODEL = "gemma3:4b"  # besseres Deutsch und schneller als llama3.1:8b (Vergleich am Pi, 2026-12-04)
KEEP_ALIVE = "30m"           # so lange bleibt das Modell nach einer Frage geladen
ASK_TIMEOUT_S = 600.0        # Laden von der SD-Karte (1-3 min) und ein Gedanke
SHORT_TIMEOUT_S = 10.0       # Anfragen, bei denen das Modell nichts rechnet
RETRY_S = 2.0
ERROR_ANSWER = "Fehler: Keine Antwort"
EMPTY_ANSWER = "Leere Antwort"


class Aborted(Exception):
    """Abgebrochen (cancel) oder Frist abgelaufen."""


def model_name() -> str:
    return (os.getenv("ZITAT_MODELL") or "").strip() or DEFAULT_MODEL


def _talk(conn, method, path, body, on_message) -> None:
    data = None if body is None else json.dumps(body).encode("utf-8")
    conn.request(method, path, data, {"Content-Type": "application/json"})
    response = conn.getresponse()
    if response.status != 200:
        raise RuntimeError("Ollama %d: %s" % (response.status,
                                              response.read(300).decode("utf-8", "replace")))
    while True:
        line = response.readline()
        if not line:
            return
        if line.strip():
            message = json.loads(line)
            if "error" in message:
                raise RuntimeError("Ollama: %s" % message["error"])
            on_message(message)


def _exchange(method, path, body=None, on_message=None, cancel=None, timeout_s=SHORT_TIMEOUT_S):
    """Eine Anfrage an Ollama; on_message bekommt jede JSON-Zeile der Antwort.

    cancel (threading.Event) und timeout_s brechen auch mitten im Warten ab (Aborted): Die
    Verbindung geht zu, und Ollama hoert auf zu rechnen. Gelesen wird in einem eigenen Thread,
    weil das Schliessen einen wartenden Lesevorgang nicht auf jedem System weckt."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout_s)
    end = time.monotonic() + timeout_s
    conn.connect()
    sock = conn.sock
    finished, aborted = threading.Event(), threading.Event()
    errors = []

    def deliver(message) -> None:
        if on_message is not None and not aborted.is_set():
            on_message(message)

    def work() -> None:
        try:
            _talk(conn, method, path, body, deliver)
        except Exception as exc:
            errors.append(exc)
        finally:
            conn.close()
            finished.set()

    threading.Thread(target=work, name="ollama", daemon=True).start()
    while not finished.wait(0.1):
        if (cancel is not None and cancel.is_set()) or time.monotonic() >= end:
            aborted.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # schon zu
            raise Aborted()
    if errors:
        raise errors[0]


def _chat(messages, progress, cancel, timeout_s) -> str:
    parts, done = [], []

    def on_message(message) -> None:
        text = message.get("message", {}).get("content") or ""
        if text:
            parts.append(text)
            if progress is not None:
                progress(len(parts), None)
        if message.get("done"):
            done.append(message)
            if progress is not None:
                progress(message.get("eval_count") or len(parts),
                         (message.get("eval_duration") or 0) / 1e9)

    _exchange("POST", "/api/chat", {
        "model": model_name(),
        "messages": messages,
        "stream": True,
        "think": False,
        "keep_alive": KEEP_ALIVE,
        # num_predict: vier Gedanken mit je hoechstens 96 Zeichen; ein Modell, das nicht aufhoert, haelt so an
        "options": {"temperature": 0.8, "num_predict": 170, "num_ctx": 2048},
    }, on_message, cancel, timeout_s)
    if not done:
        raise RuntimeError("Antwort von Ollama unvollstaendig")
    return "".join(parts)


def write_to_ai(messages, retries: int = 2, progress=None, cancel=None,
                timeout_s: float = ASK_TIMEOUT_S) -> str:
    """Antwort des Modells; "Leere Antwort" oder "Fehler: ..." wie bei groqAPI.

    progress(tokens, sekunden) laeuft bei jedem Token (sekunden ist None) und am Ende mit der
    Bilanz von Ollama. timeout_s gilt fuer alle Versuche zusammen."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    end = time.monotonic() + timeout_s
    for attempt in range(retries):
        left = end - time.monotonic()
        if left <= 0:
            break
        try:
            answer = _chat(messages, progress, cancel, left)
            return answer if answer.strip() else EMPTY_ANSWER
        except Aborted:
            log.info("Anfrage an Ollama abgebrochen")
            break
        except Exception as exc:
            log.error("Ollama, Versuch %d: %s", attempt + 1, exc)
        if attempt + 1 < retries:
            time.sleep(RETRY_S)
    return ERROR_ANSWER


def load(cancel=None) -> None:
    """Laedt das Modell ins RAM; kehrt zurueck, wenn es bereit ist. Wirft bei einem Fehler.

    Ein zweiter Versuch: Kurz nach dem Start stellt der Pi seine Uhr, und Ollama haelt den Sprung
    fuer eine abgelaufene Frist ("timed out waiting for llama-server", gesehen am 2026-12-04)."""
    body = {"model": model_name(), "stream": False, "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": 2048}}  # wie in _chat: sonst laedt Ollama neu
    try:
        _exchange("POST", "/api/generate", body, cancel=cancel, timeout_s=ASK_TIMEOUT_S)
    except RuntimeError as exc:
        log.warning("Modell nicht geladen, noch ein Versuch: %s", exc)
        time.sleep(RETRY_S)
        _exchange("POST", "/api/generate", body, cancel=cancel, timeout_s=ASK_TIMEOUT_S)


def unload() -> None:
    """Gibt das RAM des Modells frei. Ohne Ollama ist nichts zu tun."""
    try:
        _exchange("POST", "/api/generate",
                  {"model": model_name(), "stream": False, "keep_alive": 0})
    except Exception as exc:
        log.info("Modell nicht entladen: %s", exc)


def _has_model() -> bool:
    found = []
    _exchange("GET", "/api/tags", on_message=lambda m: found.extend(m.get("models") or []))
    wanted = model_name()
    if ":" not in wanted:
        wanted += ":latest"
    return any(entry.get("name") == wanted for entry in found)


def wait_until_ready(timeout_s: float) -> bool:
    """True, sobald Ollama laeuft und das Modell da ist; False, wenn es fehlt oder nach timeout_s
    noch niemand antwortet (der Dienst startet neben diesem Programm)."""
    end = time.monotonic() + timeout_s
    while True:
        try:
            if _has_model():
                return True
            log.error("Das Modell %s fehlt: ollama pull %s", model_name(), model_name())
            return False
        except Exception as exc:
            if time.monotonic() >= end:
                log.error("Ollama antwortet nicht: %s", exc)
                return False
        time.sleep(min(RETRY_S, max(0.0, end - time.monotonic())))
