from app.driver.chatbot.groqAPI import write_to_ai
from app.driver.database.mysql import get_previous_answers, save_answer
from app.applications.Quiz.prompt import CHECK_TEMPLATE, PROMPT_TEMPLATE

import logging
import re

log = logging.getLogger(__name__)

QUIZ_TEMPERATURE = 0.3   # wenig Zufall: weniger erfundene Fakten
CHECK_TEMPERATURE = 0.0
TRIES = 3                # so viele Fragen, bis eine die Pruefung besteht


def passes_check(quiz: dict, ask=None) -> bool:
    """Zweiter Durchgang: nur eine Frage mit URTEIL: JA kommt auf die Wand."""
    ask = ask or write_to_ai
    try:
        answer = ask(CHECK_TEMPLATE.format(**quiz), temperature=CHECK_TEMPERATURE)
    except Exception:
        log.exception("Faktenpruefung fehlgeschlagen")
        return False
    verdict = re.findall(r"URTEIL:\s*\**\s*(JA|NEIN)", answer.upper())
    ok = bool(verdict) and verdict[-1] == "JA"
    if not ok:
        log.warning("Quizfrage verworfen (Pruefung: %s): %s -> %s",
                    verdict[-1] if verdict else "kein Urteil", quiz["frage"], quiz["lösung"])
    return ok


class AIQuizGenerator:
    def __init__(self, db_key="quiz"):
        self.db_key = db_key

    def generate_quiz(self):
        # 1. Alte Fragen holen
        previous_questions = get_previous_answers(self.db_key)

        # 2. Als String formatieren
        if previous_questions:
            previous_text = "\n".join(previous_questions)
        else:
            previous_text = "Keine bisherigen Fragen."

        # 3. Prompt verwenden
        prompt = PROMPT_TEMPLATE.format(previous_text=previous_text)

        # 4. Erzeugen und gegenpruefen; nur eine gepruefte Frage kommt auf die Wand
        for _ in range(TRIES):
            response = write_to_ai(prompt, temperature=QUIZ_TEMPERATURE)
            print(f"response: {response}\n")
            parsed = self.parse_response(response)
            if parsed["frage"] == "Keine Frage erhalten":
                return parsed
            if passes_check(parsed):
                save_answer(parsed["frage"], self.db_key)
                return parsed
        raise RuntimeError("keine Quizfrage hat die Faktenpruefung bestanden")

    def parse_response(self, text):
        data = {
            "frage": "Keine Frage erhalten",
            "lösung": "Keine Lösung erhalten",
            "hinweis1": "Kein Hinweis 1",
            "hinweis2": "Kein Hinweis 2",
            "hinweis3": "Kein Hinweis 3",
        }

        # Markdown entfernen
        text = text.replace("**", "")

        # Flexible Patterns
        patterns = {
            "frage": r"FRAGE:\s*(.+)",
            "lösung": r"L[ÖO]SUNG:\s*(.+)",
            "hinweis1": r"HINWEIS\s*1.*?:\s*(.+)",
            "hinweis2": r"HINWEIS\s*2.*?:\s*(.+)",
            "hinweis3": r"HINWEIS\s*3.*?:\s*(.+)",
        }

        for key, pattern in patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                data[key] = match.group(1).strip()

        return data