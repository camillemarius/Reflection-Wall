# driver/audio/mic.py
# Mikrofon als Ringpuffer: der Stream schreibt laufend, latest() gibt die juengsten Werte.
import logging
import threading

import numpy as np

from app.driver.audio.spectrum import FFT_SIZE, SAMPLE_RATE

BLOCK = 1024
log = logging.getLogger(__name__)


class MicError(Exception):
    pass


class MicRing:
    def __init__(self, sample_rate: int = SAMPLE_RATE, size: int = FFT_SIZE, device=None,
                 stream_factory=None, on_block=None) -> None:
        self.sample_rate = sample_rate
        self._buf = np.zeros(size, dtype=np.float32)
        self._lock = threading.Lock()
        self._device = device
        self._stream_factory = stream_factory
        self._stream = None
        self._on_block = on_block  # bekommt jeden Block (Takterkennung), im Thread des Streams
        self.blocks = 0  # Anzahl gelieferter Bloecke: steht sie still, liefert das Mikrofon nichts

    def _callback(self, indata, frames, time_info, status) -> None:
        data = np.asarray(indata, dtype=np.float32)
        data = data[:, 0] if data.ndim > 1 else data
        with self._lock:
            n = min(len(data), len(self._buf))
            self._buf = np.roll(self._buf, -n)
            self._buf[-n:] = data[-n:]
            self.blocks += 1
        if self._on_block is not None:
            try:
                self._on_block(data.copy())
            except Exception:  # ein Fehler darf den Ton nicht anhalten
                log.exception("Auswertung eines Tonblocks gescheitert")

    def start(self) -> None:
        factory = self._stream_factory
        if factory is None:
            import sounddevice as sd  # erst hier: Tests brauchen kein PortAudio
            factory = sd.InputStream
        try:
            self._stream = factory(samplerate=self.sample_rate, channels=1, dtype="float32",
                                   blocksize=BLOCK, device=self._device, callback=self._callback)
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise MicError(str(exc)) from exc

    def latest(self) -> np.ndarray:
        with self._lock:
            return self._buf.copy()

    def close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()
