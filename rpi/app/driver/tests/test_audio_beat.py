import unittest

import numpy as np

from app.driver.audio.beat import BLOCK, BeatListener, BeatTracker

SR = 44100


def music(bpm, secs=10.0, offset=0.1, seed=0, noise=0.01, hat=True):
    """Bassdrum auf jedem Schlag, Hi-Hat dazwischen, leises Rauschen."""
    rng = np.random.default_rng(seed)
    n = int(secs * SR)
    x = rng.normal(0, noise, n)
    period = 60 / bpm
    t = np.arange(int(0.12 * SR)) / SR
    kick = 0.6 * np.sin(2 * np.pi * (60 + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 25)
    m = int(0.03 * SR)
    hh = rng.normal(0, 0.15, m) * np.exp(-np.arange(m) / SR * 150)
    beat = offset
    while beat < secs:
        i = int(beat * SR)
        x[i:i + len(kick)] += kick[:max(0, n - i)]
        if hat:
            j = int((beat + period / 2) * SR)
            x[j:j + m] += hh[:max(0, n - j)]
        beat += period
    return x.astype(np.float32)


def track(x, tracker=None):
    """Wie die Tanz-App: Bloecke einspeisen und laufend (alle 0,25 s) nachfragen."""
    tracker = tracker or BeatTracker(clock=lambda: 0.0)
    blocks = len(x) // BLOCK
    for k in range(blocks):
        t = (k + 1) * BLOCK / SR
        tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=t)
        if k % 11 == 0:
            tracker.state(t)
    now = blocks * BLOCK / SR
    return tracker.state(now), now


def quiet(secs, seed=3):
    return np.random.default_rng(seed).normal(0, 0.005, int(secs * SR)).astype(np.float32)


def phase_error(state, now, bpm, offset):
    true = ((now - offset) * bpm / 60) % 1
    return ((state.phase - true + 0.5) % 1) - 0.5


class BeatTrackerTest(unittest.TestCase):
    def setUp(self):
        import app.driver.audio.beat as beat
        beat._LAST_FLOOR = None  # jeder Test beginnt ohne gemerkte Ruhe

    def test_quieter_part_of_a_long_song_is_no_pause(self):
        # Wie an der Wand 17:47: Musik etwa -30 dB, Raum -46 dB; nach einer Minute kommt eine
        # leisere Stelle (-40 dB). Die Ruhe darf nicht mitgewandert sein: kein Abbruch.
        loud = music(112, secs=60.0, noise=0.0) * 0.5
        soft = music(112, secs=4.0, noise=0.0, offset=0.5 * 60 / 112) * 0.15
        rng = np.random.default_rng(4)
        x = np.concatenate([quiet(3), loud, soft, loud[:int(4 * SR)]])
        x = x + rng.normal(0, 0.005, len(x)).astype(np.float32)
        seen = self.poll(x)
        start = next(t for t, st in seen if st.music)
        self.assertTrue(all(st.music for t, st in seen if t > start + 1.0),
                        [round(t, 1) for t, st in seen if t > start and not st.music][:5])
        self.assertLess(seen[-1][1].floor_db, -42.0)

    def test_tempo_and_beat_position(self):
        for bpm in (90, 100, 116, 128, 140, 155):
            for offset in (0.1, 0.33):
                state, now = track(music(bpm, offset=offset))
                self.assertTrue(state.music, bpm)
                self.assertLess(abs(state.bpm - bpm), 1.0, (bpm, state.bpm))
                self.assertLess(abs(phase_error(state, now, bpm, offset)), 0.1, bpm)

    def test_quiet_background_music_with_wobbly_clarity(self):
        # Wie an der Wand: Musik leise im Hintergrund (etwa -36 dBFS), Raumrauschen, Gespraech
        rng = np.random.default_rng(11)
        song = music(118, secs=14.0, noise=0.0) * 0.12
        song = song + rng.normal(0, 0.006, len(song)).astype(np.float32)
        for start in np.sort(rng.uniform(0, 13.5, 12)):  # jemand spricht dazwischen
            i = int(start * SR)
            song[i:i + int(0.2 * SR)] += rng.normal(0, 0.03, int(0.2 * SR)).astype(np.float32)
        state, _ = track(np.concatenate([quiet(4), song]))
        self.assertTrue(state.music)
        self.assertLess(abs(state.bpm - 118), 1.5)

    def test_talking_is_no_music(self):
        rng = np.random.default_rng(12)
        x = quiet(16)
        for start in np.sort(rng.uniform(4, 15.5, 40)):  # lautes, unregelmaessiges Sprechen
            i = int(start * SR)
            x[i:i + int(0.25 * SR)] += rng.normal(0, 0.05, int(0.25 * SR)).astype(np.float32)
        tracker = BeatTracker(clock=lambda: 0.0)
        for k in range(len(x) // BLOCK):
            t = (k + 1) * BLOCK / SR
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=t)
            if k % 11 == 0:
                self.assertFalse(tracker.state(t).music, round(t, 1))

    def poll(self, x):
        tracker = BeatTracker(clock=lambda: 0.0)
        seen = []
        for k in range(len(x) // BLOCK):
            t = (k + 1) * BLOCK / SR
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=t)
            if k % 11 == 0:
                seen.append((t, tracker.state(t)))
        return seen

    def test_pause_ends_the_music_quickly(self):
        # Lied pausiert 4 s: nach hoechstens 1.5 s ist Schluss, und es bleibt still
        x = np.concatenate([quiet(2), music(120, secs=10.0), quiet(4, seed=8)])
        seen = self.poll(x)
        self.assertTrue(any(st.music for t, st in seen if t < 12.0))
        self.assertTrue(all(not st.music for t, st in seen if t >= 13.5))

    def test_song_change_stops_then_takes_the_new_tempo(self):
        # Wie an der Wand: Lied zu Ende, 2 s Pause, naechstes Lied mit anderem Tempo
        x = np.concatenate([quiet(2), music(118, secs=12.0), quiet(2, seed=8),
                            music(105, secs=14.0, seed=2)])
        seen = self.poll(x)
        start = next(t for t, st in seen if st.music)
        self.assertLess(start - 2.0, 6.0)  # Musik nach hoechstens 6 s erkannt
        self.assertTrue(any(not st.music for t, st in seen if 14.0 < t < 16.2))  # Pause gesehen
        back = next(t for t, st in seen if t > 16.0 and st.music)
        self.assertLess(back - 16.0, 7.0)  # das neue Lied nach hoechstens 7 s
        late = [st.bpm for t, st in seen if t > back + 1.0]
        self.assertTrue(all(abs(b - 105) < 1.5 for b in late), late[:5])

    def test_loud_part_without_clear_beat_keeps_tempo_and_beat(self):
        # Wie an der Wand: in einer Strophe ist der Beat kaum zu hoeren, die Musik laeuft laut weiter
        rng = np.random.default_rng(21)
        n = int(8 * SR)
        t = np.arange(n) / SR
        pad = (0.08 * np.sin(2 * np.pi * 220 * t) * (1 + 0.3 * np.sin(2 * np.pi * 0.7 * t))
               + rng.normal(0, 0.02, n)).astype(np.float32)
        x = np.concatenate([quiet(2), music(120, secs=10.0, offset=0.1), pad, quiet(10, seed=5)])
        tracker = BeatTracker(clock=lambda: 0.0)
        seen = []
        for k in range(len(x) // BLOCK):
            now = (k + 1) * BLOCK / SR
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=now)
            if k % 11 == 0:
                seen.append((now, tracker.state(now)))
        during = [(now, st) for now, st in seen if 12.5 <= now <= 20.0]
        self.assertTrue(all(st.music for _, st in during))
        self.assertTrue(all(abs(st.bpm - 120) < 1.5 for _, st in during))
        for now, st in during:  # der Schlag laeuft im alten Raster weiter
            true = ((now - 2.0 - 0.1) * 2) % 1
            self.assertLess(abs(((st.phase - true + 0.5) % 1) - 0.5), 0.15, now)
        self.assertFalse(seen[-1][1].music)  # in der Stille danach endet es

    def test_bass_only(self):
        state, now = track(music(120, hat=False))
        self.assertLess(abs(state.bpm - 120), 1.0)
        self.assertLess(abs(phase_error(state, now, 120, 0.1)), 0.1)

    def test_no_music(self):
        rng = np.random.default_rng(5)
        self.assertFalse(track(rng.normal(0, 0.01, 10 * SR).astype(np.float32))[0].music)
        self.assertFalse(track(np.zeros(10 * SR, dtype=np.float32))[0].music)
        x = rng.normal(0, 0.01, 10 * SR)
        for start in np.sort(rng.uniform(0, 9.8, 25)):  # unregelmaessig, wie Sprechen
            i = int(start * SR)
            x[i:i + int(0.15 * SR)] += rng.normal(0, 0.1, int(0.15 * SR))
        self.assertFalse(track(x.astype(np.float32))[0].music)

    def test_faint_regular_ticking_in_a_quiet_room_is_no_music(self):
        # Wie am 5.12. an der Wand: ein leises, regelmaessiges Geraeusch galt kurz als 82 BPM
        rng = np.random.default_rng(9)
        x = rng.normal(0, 0.005, 12 * SR)  # Raum etwa -46 dBFS
        click = rng.normal(0, 0.02, int(0.01 * SR))
        beat = 0.2
        while beat < 11.9:
            i = int(beat * SR)
            x[i:i + len(click)] += click
            beat += 60 / 82
        tracker = BeatTracker(clock=lambda: 0.0)
        for k in range(len(x) // BLOCK):
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK].astype(np.float32), t=(k + 1) * BLOCK / SR)
            if k % 11 == 0:  # wie die Tanz-App: laufend nachfragen
                self.assertFalse(tracker.state((k + 1) * BLOCK / SR).music, k)

    def test_music_after_quiet_room_is_found(self):
        rng = np.random.default_rng(4)
        quiet = rng.normal(0, 0.005, 6 * SR).astype(np.float32)
        x = np.concatenate([quiet, music(120, noise=0.005) * 0.3])  # leise Musik, etwa -30 dBFS
        tracker = BeatTracker(clock=lambda: 0.0)
        for k in range(len(x) // BLOCK):
            t = (k + 1) * BLOCK / SR
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=t)
            state = tracker.state(t)
        self.assertTrue(state.music)
        self.assertLess(abs(state.bpm - 120), 1.0)

    def test_needs_a_few_seconds_first(self):
        state, _ = track(music(120, secs=2.0))
        self.assertFalse(state.music)

    def test_phase_runs_on_between_estimates(self):
        tracker = BeatTracker(clock=lambda: 0.0)
        x = music(120)
        for k in range(len(x) // BLOCK):
            tracker.feed(x[k * BLOCK:(k + 1) * BLOCK], t=(k + 1) * BLOCK / SR)
        now = len(x) // BLOCK * BLOCK / SR
        a = tracker.state(now)
        b = tracker.state(now + 0.125)  # ein Viertel Schlag spaeter, noch dieselbe Schaetzung
        self.assertAlmostEqual((b.phase - a.phase) % 1, 0.25, places=2)


class BeatListenerTest(unittest.TestCase):
    def test_feeds_blocks_and_closes(self):
        rings = []

        class Ring:
            def __init__(self, on_block):
                self.on_block, self.closed = on_block, False
                rings.append(self)

            def start(self):
                pass

            def close(self):
                self.closed = True

        now = [0.0]
        listener = BeatListener(ring_factory=Ring,
                                tracker=BeatTracker(clock=lambda: now[0]))
        listener.start()
        x = music(120)
        for k in range(len(x) // BLOCK):
            now[0] = (k + 1) * BLOCK / SR
            rings[0].on_block(x[k * BLOCK:(k + 1) * BLOCK])
            if k % 11 == 0:
                listener.state()
        self.assertTrue(listener.state().music)
        listener.close()
        self.assertTrue(rings[0].closed)


if __name__ == "__main__":
    unittest.main()
