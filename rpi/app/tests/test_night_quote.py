import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import gedankenketten, night_quote, topics
from app.tests.vectors import load_vectors


class QuoteVectorTest(unittest.TestCase):
    def test_quote_fits_follows_the_shared_cases(self):
        cases = [v for v in load_vectors("quote_vectors.json") if v["kind"] == "check"]
        self.assertGreaterEqual(len(cases), 15)
        for v in cases:
            with self.subTest(v["name"]):
                self.assertEqual(night_quote.quote_fits(v["text"]), v["acceptable"] == 1)

    def test_clean_quote_follows_the_shared_cases(self):
        cases = [v for v in load_vectors("quote_vectors.json") if v["kind"] == "clean"]
        self.assertGreaterEqual(len(cases), 15)
        for v in cases:
            with self.subTest(v["name"]):
                self.assertEqual(night_quote.clean_quote(v["raw"]), v["cleaned"])


SYSTEM = night_quote.SYSTEM_PROMPT
GOOD = "Mut ist leise"
TOO_LONG = "x" * 97


class FakeAsk:
    """Gibt feste Antworten der Reihe nach zurueck; eine Exception wird geworfen."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class MakeNightQuoteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def test_messages_carry_yesterday_and_the_move_of_the_day(self):
        system, user = night_quote.build_night_messages("Mut", "Gestern war ruhig", 8)
        self.assertTrue(system["content"].startswith(SYSTEM))
        self.assertEqual(user["content"],
                         "Thema: Mut\nGedanke von gestern: Gestern war ruhig\nAufgabe heute: " + night_quote.MOVES[1])
        first = night_quote.build_night_messages("Mut", "")[1]["content"]
        self.assertTrue(first.startswith("Thema: Mut\nHeute ist der erste Tag."))

    def test_new_topic_drops_yesterday(self):
        self.write("thema.txt", "Mut\n")
        topics.save_last_daily(self.dir, "Angst")
        ask = FakeAsk(GOOD)
        night_quote.make_night_quote("Gestern war ruhig", ask, self.dir)
        self.assertNotIn("gestern", ask.calls[0][1]["content"])

    def test_same_topic_keeps_yesterday(self):
        self.write("thema.txt", "Mut\n")
        topics.save_last_daily(self.dir, "Mut")
        ask = FakeAsk(GOOD)
        night_quote.make_night_quote("Gestern war ruhig", ask, self.dir)
        self.assertIn("Gedanke von gestern: Gestern war ruhig", ask.calls[0][1]["content"])

    def test_empty_last_topic_counts_as_new(self):
        self.write("thema.txt", "Mut\n")
        ask = FakeAsk(GOOD)
        night_quote.make_night_quote("Gestern war ruhig", ask, self.dir)
        self.assertNotIn("gestern", ask.calls[0][1]["content"])

    def test_first_fitting_answer_wins_and_topic_is_remembered(self):
        self.write("thema.txt", "Mut\n")
        ask = FakeAsk(TOO_LONG, GOOD, "Nicht gebraucht")
        result = night_quote.make_night_quote("", ask, self.dir)
        self.assertEqual(result, ("QUOTE", GOOD))
        self.assertEqual(len(ask.calls), 2)
        self.assertEqual(topics.read_last_daily(self.dir), "Mut")

    def test_cleaning_makes_answer_fit(self):
        ask = FakeAsk("  Mut über  alles!  ")
        result = night_quote.make_night_quote("", ask, self.dir)
        self.assertEqual(result, ("QUOTE", "Mut ueber alles"))

    def test_three_bad_answers_is_zu_lang(self):
        ask = FakeAsk(TOO_LONG, TOO_LONG, TOO_LONG, GOOD)
        result = night_quote.make_night_quote("", ask, self.dir)
        self.assertEqual(result, ("ERROR", "ZU_LANG"))
        self.assertEqual(len(ask.calls), 3)

    def test_ai_error_string_is_ki(self):
        ask = FakeAsk("Fehler: Zeitueberschreitung", GOOD)
        self.assertEqual(night_quote.make_night_quote("", ask, self.dir), ("ERROR", "KI"))
        self.assertEqual(len(ask.calls), 1)  # nach einem Fehler der KI keine zweite Frage

    def test_ai_exception_is_ki(self):
        ask = FakeAsk(RuntimeError("kein Netz"), GOOD)
        self.assertEqual(night_quote.make_night_quote("", ask, self.dir), ("ERROR", "KI"))
        self.assertEqual(len(ask.calls), 1)

    def test_empty_answer_fallback_is_ki(self):
        # write_to_ai gibt "Leere Antwort" zurueck, wenn auch der Rueckfall nichts liefert. Das
        # ist kein Zitat: ERROR|KI, keine zweite Frage, und .thema_zuletzt bleibt ungeschrieben.
        for raw in ("Leere Antwort", "  Leere Antwort\n"):
            with self.subTest(raw=raw):
                ask = FakeAsk(raw, GOOD)
                self.assertEqual(night_quote.make_night_quote("", ask, self.dir), ("ERROR", "KI"))
                self.assertEqual(len(ask.calls), 1)
                self.assertFalse((self.dir / topics.LAST_DAILY_FILE).exists())

    def test_failed_topic_write_still_returns_quote(self):
        # M5: eine nur lesbare SD-Karte darf die Nacht nicht scheitern lassen
        self.write("thema.txt", "Mut\n")
        with mock.patch.object(night_quote.topics, "save_last_daily",
                               side_effect=OSError("Read-only file system")) as save, \
                self.assertLogs("app.night_quote", "ERROR") as logs:
            result = night_quote.make_night_quote("", FakeAsk(GOOD), self.dir)
        self.assertEqual(result, ("QUOTE", GOOD))
        save.assert_called_once_with(self.dir, "Mut")
        self.assertIn(topics.LAST_DAILY_FILE, "\n".join(logs.output))

    def test_failed_night_keeps_last_topic(self):
        self.write("thema.txt", "Mut\n")
        topics.save_last_daily(self.dir, "Angst")
        night_quote.make_night_quote("", FakeAsk("Fehler: x"), self.dir)
        night_quote.make_night_quote("", FakeAsk(TOO_LONG, TOO_LONG, TOO_LONG), self.dir)
        self.assertEqual(topics.read_last_daily(self.dir), "Angst")

    def test_missing_topic_file_uses_default(self):
        ask = FakeAsk(GOOD)
        night_quote.make_night_quote("", ask, self.dir)
        self.assertTrue(ask.calls[0][1]["content"].startswith("Thema: " + topics.DEFAULT_TOPIC))
        self.assertEqual(topics.read_last_daily(self.dir), topics.DEFAULT_TOPIC)

    def test_a_thought_about_mistakes_is_no_error(self):
        # gemma3 schrieb am 2026-12-04 so einen Satz; "Fehler:" mit Doppelpunkt ist der Fehler
        result = night_quote.make_night_quote("", FakeAsk("Fehler sind Uebung fuer den Mut."), self.dir)
        self.assertEqual(result, ("QUOTE", "Fehler sind Uebung fuer den Mut."))

    def test_models_fit_the_wall_and_are_never_copied(self):
        for thought in gedankenketten.all_thoughts():
            text = night_quote.clean_quote(thought)
            self.assertTrue(night_quote.quote_fits(text), thought)
            self.assertNotIn(",", thought)
            self.assertTrue(night_quote.is_repeat(text, night_quote._MODELS))

    def test_harmful_sentences_never_reach_the_wall(self):
        bad = "Du denkst manchmal über Selbstmord nach."
        self.assertFalse(night_quote.is_safe(bad))
        self.assertFalse(night_quote.is_safe("Niemand braucht dich."))
        for good in gedankenketten.all_thoughts() + ["Wer liebt der wagt etwas."]:
            self.assertTrue(night_quote.is_safe(good), good)
        ask = FakeAsk(bad, bad, GOOD)
        self.assertEqual(night_quote.make_night_quote("", ask, self.dir), ("QUOTE", GOOD))
        self.assertEqual(night_quote.make_night_quote("", FakeAsk(bad, bad, bad), self.dir),
                         ("ERROR", "ZU_LANG"))

    def test_models_change_daily_and_never_show_the_topic_itself(self):
        days = [gedankenketten.examples_text("Was ist Mut", day) for day in range(8)]
        self.assertGreater(len(set(days)), 3)
        self.assertFalse(any("Thema Mut:" in text for text in days))

    def test_thoughts_are_remembered_and_dropped_with_a_new_topic(self):
        self.write("thema.txt", "Mut")
        for quote in ("Eins", "Zwei"):
            night_quote.make_night_quote("", FakeAsk(quote), self.dir)
        self.assertEqual(topics.read_thoughts(self.dir), ["Eins", "Zwei"])
        self.write("thema.txt", "Angst")
        ask = FakeAsk("Vier")
        night_quote.make_night_quote("Drei", ask, self.dir)
        self.assertNotIn("Drei", ask.calls[0][1]["content"])
        self.assertEqual(topics.read_thoughts(self.dir), ["Vier"])

    def test_the_move_changes_every_day(self):
        self.write("thema.txt", "Mut")
        topics.save_last_daily(self.dir, "Mut")
        seen = set()
        for day in range(len(night_quote.MOVES)):
            ask = FakeAsk("Gedanke Nummer %d" % day)
            night_quote.make_night_quote("Gestern", ask, self.dir, day=day)
            seen.add(ask.calls[0][1]["content"])
        self.assertEqual(len(seen), len(night_quote.MOVES))

    def test_repeats_are_dropped_unless_nothing_else_comes(self):
        self.write("thema.txt", "Mut")
        topics.save_last_daily(self.dir, "Mut")
        topics.save_thoughts(self.dir, ["Mut ist der Anfang"])
        ask = FakeAsk("Mut ist der Weg", "Angst kennt den Weg auch")
        self.assertEqual(night_quote.make_night_quote("", ask, self.dir),
                         ("QUOTE", "Angst kennt den Weg auch"))
        ask = FakeAsk(*["Mut ist der Stern"] * 3)
        self.assertEqual(night_quote.make_night_quote("", ask, self.dir), ("QUOTE", "Mut ist der Stern"))

    def test_every_thought_goes_into_the_archive_with_date_and_topic(self):
        import datetime
        self.write("thema.txt", "Mut")
        night_quote.make_night_quote("", FakeAsk("Eins"), self.dir,
                                     archive_day=datetime.date(2026, 12, 5))
        self.write("thema.txt", "Angst")
        night_quote.make_night_quote("", FakeAsk("Zwei"), self.dir,
                                     archive_day=datetime.date(2026, 12, 6))
        night_quote.make_night_quote("", FakeAsk("x" * 200, "x" * 200, "x" * 200), self.dir)
        archive = topics.read_archive(self.dir)
        self.assertEqual([(e["datum"].day, e["thema"], e["gedanke"]) for e in archive],
                         [(5, "Mut", "Eins"), (6, "Angst", "Zwei")])  # ein Fehler kommt nicht hinein

    def test_only_the_last_thoughts_stay(self):
        topics.save_thoughts(self.dir, [str(n) for n in range(30)])
        self.assertEqual(topics.read_thoughts(self.dir),
                         [str(n) for n in range(30 - topics.MAX_THOUGHTS, 30)])

    def four(self, *answers, **kwargs):
        ask = FakeAsk(*answers)
        return night_quote.make_night_quote("", ask, self.dir, count=4, **kwargs), ask

    LIST = "Hier sind sie:\n1. Stille hilft.\n2) Heute: Wind traegt weit.\n**3:** " + "x" * 97 + "\n4. Wer fragt der lebt."

    def test_model_chooses_one_of_its_thoughts(self):
        result, ask = self.four(self.LIST, "Nummer 2.")
        self.assertEqual(result, ("QUOTE", "Wind traegt weit."))  # ohne "Heute:", der zu lange fehlt
        self.assertIn("3: Wer fragt der lebt.", ask.calls[1][0]["content"])

    def test_useless_choice_takes_the_first(self):
        for choice in ("keiner", "9", "Fehler: x", RuntimeError("weg")):
            with self.subTest(choice=choice), tempfile.TemporaryDirectory() as d:
                result = night_quote.make_night_quote("", FakeAsk(self.LIST, choice), d, count=4)
                self.assertEqual(result, ("QUOTE", "Stille hilft."))

    def test_without_time_there_is_no_choice(self):
        result, ask = self.four(self.LIST, time_left=lambda: False)
        self.assertEqual((result, len(ask.calls)), (("QUOTE", "Stille hilft."), 1))


if __name__ == "__main__":
    unittest.main()
