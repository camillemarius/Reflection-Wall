import datetime
import unittest

from app.applications.clock_app import DIGIT_COLS, DIGIT_W, big_time, clock_lines, words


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


class BigTimeTest(unittest.TestCase):
    def test_digits_fill_all_four_rows(self):
        b = big_time(at(20, 25))
        for x in DIGIT_COLS:
            self.assertTrue(all(any(b[r * 24 + c] for c in range(x, x + DIGIT_W)) for r in range(4)), x)

    def test_leading_zero_of_the_hour_stays_dark(self):
        b = big_time(at(9, 7))
        self.assertFalse(any(b[r * 24 + c] for r in range(4) for c in range(DIGIT_COLS[0], DIGIT_COLS[0] + DIGIT_W)))

    def test_colon_blinks_and_digits_differ(self):
        self.assertNotEqual(big_time(at(12, 0), True), big_time(at(12, 0), False))
        self.assertNotEqual(big_time(at(12, 0)), big_time(at(12, 1)))


if __name__ == "__main__":
    unittest.main()
