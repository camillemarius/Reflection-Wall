import datetime
import unittest

from app.applications.clock_app import clock_lines, words


def at(h, m):
    return datetime.datetime(2026, 12, 5, h, m)


class WordsTest(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words(at(15, 0)), "ES IST DREI UHR")
        self.assertEqual(words(at(13, 1)), "ES IST EIN UHR")
        self.assertEqual(words(at(15, 15)), "ES IST VIERTEL NACH DREI")
        self.assertEqual(words(at(15, 30)), "ES IST HALB VIER")
        self.assertEqual(words(at(15, 25)), "ES IST FUENF VOR HALB VIER")
        self.assertEqual(words(at(15, 45)), "ES IST VIERTEL VOR VIER")
        self.assertEqual(words(at(23, 58)), "ES IST ZWOELF UHR")
        self.assertEqual(words(at(0, 20)), "ES IST ZWANZIG NACH ZWOELF")
        self.assertEqual(words(at(12, 58)), "ES IST EIN UHR")
        self.assertEqual(words(at(12, 57)), "ES IST FUENF VOR EINS")

    def test_lines(self):
        lines = clock_lines(at(18, 7))
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[3].startswith("SA 5.12."))
        self.assertTrue(lines[3].endswith("18:07"))
        self.assertTrue(all(len(line) <= 24 for line in lines))


if __name__ == "__main__":
    unittest.main()
