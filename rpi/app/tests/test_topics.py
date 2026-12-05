import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import topics


class TopicsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8")

    def test_default_topic(self):
        self.assertEqual(topics.DEFAULT_TOPIC, "Was ist der Sinn des Lebens")
        self.assertEqual(topics.read_daily(self.dir), topics.DEFAULT_TOPIC)
        self.assertEqual(topics.read_hand(self.dir), topics.DEFAULT_TOPIC)

    def test_config_dir(self):
        self.assertEqual(topics.CONFIG_DIR.name, "config")
        self.assertEqual(topics.CONFIG_DIR.parent.name, "app")

    def test_last_daily_roundtrip_and_missing(self):
        self.assertEqual(topics.read_last_daily(self.dir), "")
        topics.save_last_daily(self.dir, "Mut")
        self.assertEqual(topics.read_last_daily(self.dir), "Mut")
        self.assertEqual((self.dir / ".thema_zuletzt").read_text(encoding="utf-8"), "Mut\n")
        self.assertEqual([p.name for p in self.dir.iterdir()], [".thema_zuletzt"])

    def test_daily_read(self):
        self.write("thema.txt", "Mut\n")
        self.assertEqual(topics.read_daily(self.dir), "Mut")

    def test_hand_topic_falls_back(self):
        self.write("thema_hand.txt", "  \n")
        self.write("thema.txt", "Mut")
        self.assertEqual(topics.read_hand(self.dir), "Mut")

    def test_hand_topic_used(self):
        self.write("thema_hand.txt", "Zeit")
        self.write("thema.txt", "Mut")
        self.assertEqual(topics.read_hand(self.dir), "Zeit")

    def test_clean(self):
        cleaned = topics.clean("a\nb" + "x" * 200)
        self.assertNotIn("\n", cleaned)
        self.assertLessEqual(len(cleaned), 120)
        self.assertEqual(topics.clean("  a \t\n  b  "), "a b")

    def test_save_round_trip_and_creates_dir(self):
        target = self.dir / "neu" / "config"
        topics.save(target, "Mut\nund mehr", "Zeit")
        self.assertEqual(topics.read_daily(target), "Mut und mehr")
        self.assertEqual(topics.read_hand(target), "Zeit")
        self.assertEqual(sorted(os.listdir(target)), ["thema.txt", "thema_hand.txt"])

    def test_save_uses_replace(self):
        with mock.patch("app.topics.os.replace", wraps=os.replace) as rep:
            topics.save(self.dir, "A", "B")
        self.assertEqual(rep.call_count, 2)
        for call in rep.call_args_list:
            self.assertNotEqual(call.args[0], call.args[1])

    def test_save_empty_hand_falls_back(self):
        topics.save(self.dir, "Mut", "")
        self.assertEqual(topics.read_hand(self.dir), "Mut")


if __name__ == "__main__":
    unittest.main()


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_without_archive_the_last_thoughts_count_without_date(self):
        topics.save_thoughts(self.dir, ["Eins", "Zwei"])
        self.assertEqual(topics.read_archive(self.dir),
                         [{"datum": None, "thema": "", "gedanke": "Eins"},
                          {"datum": None, "thema": "", "gedanke": "Zwei"}])

    def test_append_keeps_order_and_skips_broken_lines(self):
        import datetime
        topics.append_archive(self.dir, datetime.date(2026, 12, 5), "Mut", "Eins  zwei")
        with open(self.dir / topics.ARCHIVE_FILE, "a", encoding="utf-8") as handle:
            handle.write('{"datum": "2026-12-0\n')  # Stromausfall mitten im Schreiben
        topics.append_archive(self.dir, datetime.date(2026, 12, 6), "Mut", "Über allem")
        archive = topics.read_archive(self.dir)
        self.assertEqual([e["gedanke"] for e in archive], ["Eins zwei", "Über allem"])
        self.assertEqual(archive[1]["datum"], datetime.date(2026, 12, 6))
        self.assertEqual(len(archive), 2)

    def test_empty_archive_file_means_no_thoughts(self):
        topics.save_thoughts(self.dir, ["Eins"])
        (self.dir / topics.ARCHIVE_FILE).write_text("", encoding="utf-8")
        self.assertEqual(topics.read_archive(self.dir), [])
