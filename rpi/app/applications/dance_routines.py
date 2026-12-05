# applications/dance_routines.py
# Tanz zur Musik (TANZ 3D mit Mikrofon): nur Tanz, keine Zuschauer, kein BRAVO, kein Abgang.
# Zuerst die Begruessung: einer steht in der Mitte und winkt, dann marschieren die anderen ein.
# Danach folgt alle acht Schlaege eine neue Nummer: eine Bewegung in einer Aufstellung (alle
# gleich, Kanon, gespiegelt, abwechselnd, Solo mit Begleitung) oder das Karussell.
#
# Der Stil richtet sich nach der Musik. Ein Genre erkennt die Wand nicht wirklich; sie nimmt, was
# sie messen kann: das Tempo und wie viel vom Klang im Bass liegt.
#   RUHIG  unter 100 BPM: wiegen, Arme schwingen, Welle
#   POP    100 bis 122 BPM: Grundschritt, Huefte, Disco, Drehen
#   CLUB   ab 122 BPM mit viel Bass: pumpen, springen, Arme hoch
#   ROCK   ab 122 BPM mit wenig Bass: Kicks, Headbangen, springen
from app.applications.dance_app import (
    CHOREO, D6, FULL, K_AB, Pz, _einmarsch, _hash, _ring_bild, put_fig,
)
from app.driver.display.segments import new_buffer

PHRASE = 16          # Halbtakte je Nummer (acht Schlaege)
WAVE_HT = 8          # Begruessung: so lange winkt der in der Mitte
EIN_TANZ = 19        # ab hier tanzen beim Einmarsch alle (wie dance_app.EIN_TANZ)
GREET = WAVE_HT + EIN_TANZ
WAIT_POSE = Pz("F", "down", "down", "stand")
BASS_CLUB = 1.3      # Bass je Frequenzlinie / Mittel; ab hier gilt schnelle Musik als CLUB
                     # (an der Wand: Lied mit wenig Bass 1.1, kraeftige Bassdrum 1.4 bis 1.6)


def _rep(*poses):
    return [poses[i % len(poses)] for i in range(8)]


# Je acht Posen, eine je Schlag
MOVES = {
    "grund": CHOREO[0],
    "huefte": CHOREO[1],
    "drehen": CHOREO[2],
    "disco": CHOREO[3],
    "pumpen": CHOREO[4],
    "kicks": CHOREO[5],
    "wiegen": _rep(Pz("SR", "fwd", "fwd", "stand"), Pz("F", "out", "out", "stand"),
                   Pz("SL", "fwd", "fwd", "stand"), Pz("F", "out", "out", "stand")),
    "schwingen": _rep(Pz("F", "upout", "down", "stand"), Pz("F", "out", "out", "stand"),
                      Pz("F", "down", "upout", "stand"), Pz("F", "wave", "wave", "stand")),
    "springen": _rep(Pz("F", "down", "down", "squat", 1), Pz("F", "up", "up", "wide")),
    "arme_hoch": _rep(Pz("F", "up", "up", "stand"), Pz("F", "upout", "upout", "wide"),
                      Pz("F", "up", "up", "stand"), Pz("F", "out", "out", "wide")),
    "headbang": _rep(Pz("F", "downout", "downout", "wide"),
                     Pz("F", "downout", "downout", "wide", 1)),
    "zeigen": _rep(Pz("F", "upout", "hip", "kneeL"), Pz("F", "down", "hip", "stand"),
                   Pz("F", "upout", "hip", "kneeL"), Pz("F", "hip", "upout", "kneeR")),
}

FORMATIONS = ("gleich", "kanon", "spiegel", "abwechselnd", "solo")

STYLES = {
    "RUHIG": ("wiegen", "schwingen", "grund", "drehen"),
    "POP": ("grund", "huefte", "disco", "drehen", "zeigen", "schwingen"),
    "CLUB": ("pumpen", "springen", "arme_hoch", "huefte", "grund"),
    "ROCK": ("kicks", "headbang", "springen", "arme_hoch", "pumpen"),
}
# Wellen (La Ola durch die Reihe) und Karussell passen zu jedem Stil
EXTRA = {"RUHIG": ("welle",), "POP": ("welle", "karussell"), "CLUB": ("karussell",),
         "ROCK": ("welle",)}


def style_for(bpm: float, bass: float) -> str:
    if bpm < 100:
        return "RUHIG"
    if bpm < 122:
        return "POP"
    return "CLUB" if bass >= BASS_CLUB else "ROCK"


_MIRROR_VIEW = {"SR": "SL", "SL": "SR"}
_MIRROR_LEGS = {"kneeL": "kneeR", "kneeR": "kneeL", "kickL": "kickR", "kickR": "kickL"}


def mirrored(p):
    """Dieselbe Pose seitenverkehrt."""
    v, la, ra, lg, sh = p
    if v in _MIRROR_VIEW:
        return (_MIRROR_VIEW[v], la, ra, lg, sh)
    return (v, ra, la, _MIRROR_LEGS.get(lg, lg), sh)


def _pose(move, beat):
    return MOVES[move][beat % 8]


def draw_routine(b, move, formation, k):
    """Eine Nummer: k = Halbtakt in der Nummer (0..PHRASE-1)."""
    beat = k >> 1
    for j, col in enumerate(D6):
        if formation == "gleich":
            p = _pose(move, beat)
        elif formation == "kanon":
            p = _pose(move, beat - j) if beat >= j else WAIT_POSE
        elif formation == "spiegel":
            p = _pose(move, beat)
            p = mirrored(p) if j >= 3 else p
        elif formation == "abwechselnd":
            p = _pose(move, beat + (j % 2))
        else:  # solo: die zwei in der Mitte tanzen, die anderen wippen im Grundschritt
            p = _pose(move, beat) if j in (2, 3) else _pose("grund", beat)
            p = mirrored(p) if j == 3 else p
        put_fig(b, col, p)


def _welle(b, k):
    p = k % 8 - 1
    for j, col in enumerate(D6):
        d = abs((5 - j if (k // 8) % 2 else j) - p)
        if d == 0:
            put_fig(b, col, Pz("F", "up", "up", "wide"))
        elif d == 1:
            put_fig(b, col, Pz("F", "upout", "upout", "stand"))
        else:
            put_fig(b, col, Pz("F", "down", "down", "stand"))


def _greeting(b, k, q):
    if k < WAVE_HT:  # in der Mitte winken
        put_fig(b, 12, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))
        return
    _einmarsch(k - WAVE_HT, b)


class MusicShow:
    """Plant die Nummern beim ersten Abruf: einmal gewaehlt, bleibt eine Nummer, wie sie ist."""

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed
        self._plan = []  # (Start-Halbtakt, Laenge, Bewegung, Aufstellung)
        self.style = "POP"

    def set_style(self, style: str) -> None:
        if style in STYLES:
            self.style = style

    def _choose(self, number: int, start: int):
        recent = [entry[2] for entry in self._plan[-2:]]  # die letzten zwei Bewegungen
        prev_formation = self._plan[-1][3] if self._plan else None
        options = [(m, f) for m in STYLES[self.style] for f in FORMATIONS]
        options += [(e, "") for e in EXTRA[self.style]]
        fresh = [o for o in options
                 if o[0] not in recent and not (o[1] and o[1] == prev_formation)]
        options = fresh or options
        pick = options[int(_hash(self._seed + 7, number) * len(options)) % len(options)]
        length = K_AB if pick[0] == "karussell" else PHRASE
        return (start, length, pick[0], pick[1])

    def routine_at(self, h: int):
        """(Bewegung, Aufstellung, Halbtakt darin) zum Halbtakt h nach der Begruessung."""
        while not self._plan or self._plan[-1][0] + self._plan[-1][1] <= h:
            start = self._plan[-1][0] + self._plan[-1][1] if self._plan else 0
            self._plan.append(self._choose(len(self._plan), start))
        for start, length, move, formation in reversed(self._plan):
            if start <= h:
                return move, formation, h - start
        raise AssertionError("unerreichbar")

    def frame(self, h: int, q: int = 0) -> list:
        b = new_buffer()
        if h < GREET:
            _greeting(b, h, q)
            return b
        move, formation, k = self.routine_at(h - GREET)
        if move == "karussell":
            b[:] = _ring_bild(k + q / 4)[0]
        elif move == "welle":
            _welle(b, k)
        else:
            draw_routine(b, move, formation, k)
        return b

    def levels(self, h: int, q: int = 0) -> tuple:
        if h < GREET:
            return FULL
        move, _, k = self.routine_at(h - GREET)
        return _ring_bild(k + q / 4)[1] if move == "karussell" else FULL


def waiting_frame() -> list:
    """Vor der Musik: einer steht in der Mitte und wartet."""
    b = new_buffer()
    put_fig(b, 12, WAIT_POSE)
    return b

