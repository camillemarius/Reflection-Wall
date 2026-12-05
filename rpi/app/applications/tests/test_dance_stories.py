import unittest

from app.applications.dance_app import put_fig
from app.applications.dance_routines import MOVES
from app.applications.dance_scenes import SCENES, Stage, WORDS
from app.applications.dance_stories import STORIES, T_IDLE, T_UP
from app.driver.display.ascii_map import ASCII_16SEG
from app.driver.display.segments import COLS, new_buffer


def frame(name, k, q=0, place=12, extra=0):
    b = new_buffer()

    def dance(buf, col):
        put_fig(buf, col, MOVES["grund"][0])
    SCENES[name](b, k, q, Stage(place=place, dance=dance, extra=extra))
    return b


def lit(b):
    return sum(1 for m in b if m)


class StoryTest(unittest.TestCase):
    def test_all_stories_are_scenes(self):
        self.assertTrue(set(STORIES) <= set(SCENES))
        self.assertEqual(len(SCENES), 20)

    def test_tree_grows_and_goes(self):
        sizes = [lit(frame("baum", k)) for k in (5, 9, 13)]
        self.assertTrue(sizes[0] < sizes[1] < sizes[2], sizes)
        self.assertLess(lit(frame("baum", 31)), sizes[2])

    def test_snowman_is_built_and_melts(self):
        built = [lit(frame("schneemann", k)) for k in (3, 6, 8, 11)]
        self.assertEqual(built, sorted(built))
        self.assertLess(lit(frame("schneemann", 31)), built[-1])

    def test_word_is_painted_shown_and_wiped(self):
        for extra in range(len(WORDS)):
            word = WORDS[extra]
            letters = lambda b: [b[COLS + c] for c in range(20) if b[COLS + c] in {ASCII_16SEG[ch] for ch in word}]
            self.assertLess(len(letters(frame("malen", 8, extra=extra))), len(word))
            self.assertEqual(len(letters(frame("malen", 22, extra=extra))), len(word))
            self.assertLess(len(letters(frame("malen", 31, extra=extra))), len(word))

    def test_he_rides_off_on_the_train(self):
        riding = [k for k in range(32) if any(m in (T_UP, T_IDLE) for m in frame("zug", k)[COLS:2 * COLS])]
        self.assertTrue(riding and riding[-1] >= 20)

    def test_umbrella_in_the_rain(self):
        b = frame("regen", 12)
        self.assertTrue(b[11] and b[13])  # Schirm links und rechts ueber ihm

    def test_every_story_from_every_place(self):
        for name in STORIES:
            for place in (6, 12, 18):
                for k in range(32):
                    b = frame(name, k, place=place)
                    self.assertTrue(all(0 <= m <= 0xFFFF for m in b))


if __name__ == "__main__":
    unittest.main()
