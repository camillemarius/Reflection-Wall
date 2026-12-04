# driver/chatbot/quote_ai.py
# Waehlt die KI fuer das Zitat der Nacht und REFLECTION: ZITAT_KI=lokal|groq in .env.
# Fehlt der Eintrag oder ist er unbekannt, gilt lokal. Kein Rueckfall von lokal auf Groq.
import os

from app.driver.chatbot import localAPI


def is_local() -> bool:
    return (os.getenv("ZITAT_KI") or "").strip().lower() != "groq"


def ask(messages, progress=None, cancel=None) -> str:
    if is_local():
        return localAPI.write_to_ai(messages, progress=progress, cancel=cancel)
    from app.driver.chatbot.groqAPI import write_to_ai  # erst hier: braucht das Paket groq
    return write_to_ai(messages)


def load(cancel=None) -> None:
    if is_local():
        localAPI.load(cancel)


def unload() -> None:
    """Vor dem Chat: Whisper und das grosse Modell passen zusammen nicht sicher ins RAM."""
    if is_local():
        localAPI.unload()
