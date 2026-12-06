from groq import Groq
import os
import time
import logging
import threading
from dotenv import load_dotenv

load_dotenv()

_client_instance = None


def _client():
    """Legt den Groq-Client beim ersten Aufruf an (nicht beim Import)."""
    global _client_instance
    if _client_instance is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY fehlt")
        _client_instance = Groq(api_key=api_key)
    return _client_instance

# Global Rate Limit Schutz (thread-safe)
LAST_REQUEST_TIME = 0
MIN_DELAY = 2  # Sekunden
lock = threading.Lock()


def rate_limit():
    global LAST_REQUEST_TIME

    with lock:
        now = time.time()
        diff = now - LAST_REQUEST_TIME

        if diff < MIN_DELAY:
            time.sleep(MIN_DELAY - diff)

        LAST_REQUEST_TIME = time.time()


def write_to_ai(messages, retries: int = 4, temperature: float = 0.7) -> str:
    """
    messages: List[dict] oder String

    Beispiel:
    [
        {"role": "system", "content": "Du bist ein Assistent."},
        {"role": "user", "content": "Hallo"}
    ]
    """

    # Input normalisieren
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]

    if not isinstance(messages, list):
        raise TypeError("messages must be a list of dicts or a string")

    print("Frage an AI:", messages)

    _client()  # fehlender Schluessel soll wie bisher als ValueError herauskommen

    for attempt in range(retries):
        try:
            rate_limit()

            completion = _client().chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=messages,
                temperature=temperature,
                max_completion_tokens=512,
                top_p=1,
                stream=True
            )

            full_answer = ""

            for chunk in completion:
                if not chunk or not chunk.choices:
                    continue

                text = chunk.choices[0].delta.content or ""
                full_answer += text

            if not full_answer.strip():
                raise ValueError("Leere Antwort")

            return full_answer

        except Exception as e:
            wait_time = min(2 ** attempt, 30)

            logging.error(f"Versuch {attempt + 1}: {e}")
            logging.info(f"Retry in {wait_time}s")

            time.sleep(wait_time)

    return fallback_non_stream(messages, temperature)


def fallback_non_stream(messages, temperature: float = 0.7) -> str:
    try:
        logging.info("Fallback ohne Streaming")

        rate_limit()

        completion = _client().chat.completions.create(
            # anderer Hersteller als oben: schaltet Groq ein Modell ab, antwortet das andere
            model="qwen/qwen3.8-27b",
            messages=messages,
            temperature=temperature,
            max_completion_tokens=512,
            stream=False
        )

        content = completion.choices[0].message.content
        return content if content else "Leere Antwort"

    except Exception as e:
        logging.error(f"Fallback fehlgeschlagen: {e}")
        return "Fehler: Keine Antwort"