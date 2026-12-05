# applications/dance_routines.py
# Tanz zur Musik (TANZ 3D mit Mikrofon): ein einzelner Taenzer, keine Zuschauer, kein BRAVO.
# Sechs Taenzer waren zu hektisch zum Zuschauen (Owner 2026-12-05: "einen Taenzer fast
# spannender"). Zuerst winkt er in der Mitte; danach folgt alle acht Schlaege eine neue Nummer:
# eine Bewegung, manchmal gespiegelt oder im halben Tempo, und ab und zu geht er vorher an einen
# anderen Platz (links, Mitte, rechts).
#
# Der Stil richtet sich nach der Musik. Ein Genre erkennt die Wand nicht wirklich; sie nimmt, was
# sie messen kann: das Tempo und wie viel vom Klang im Bass liegt.
#   RUHIG  unter 100 BPM: wiegen, Arme schwingen, Grundschritt, drehen
#   POP    100 bis 122 BPM: Grundschritt, Huefte, Disco, drehen, zeigen, schwingen
#   CLUB   ab 122 BPM mit viel Bass: pumpen, springen, Arme hoch, Huefte
#   ROCK   ab 122 BPM mit wenig Bass: Kicks, Headbangen, springen, Arme hoch
from app.applications.dance_app import CHOREO, FULL, Pz, _hash, _walk, put_fig
from app.driver.display.segments import new_buffer

PHRASE = 16          # Halbtakte je Nummer (acht Schlaege)
GREET = 8            # Begruessung: so lange winkt er in der Mitte
WALK_HT = 4          # so lange geht er an einen neuen Platz (zwei Schlaege)
PLACES = (6, 12, 18)
HOME = 12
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

VARIANTS = ("normal", "spiegel", "langsam")

STYLES = {
    "RUHIG": ("wiegen", "schwingen", "grund", "drehen"),
    "POP": ("grund", "huefte", "disco", "drehen", "zeigen", "schwingen"),
    "CLUB": ("pumpen", "springen", "arme_hoch", "huefte", "grund"),
    "ROCK": ("kicks", "headbang", "springen", "arme_hoch", "pumpen"),
}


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


def pose_in(move: str, variant: str, beat: int):
    """Pose der Bewegung im Schlag beat der Nummer."""
    if variant == "langsam":
        return MOVES[move][(beat // 2) % 8]
    p = MOVES[move][beat % 8]
    return mirrored(p) if variant == "spiegel" and (beat // 2) % 2 else p


class MusicShow:
    """Plant die Nummern beim ersten Abruf: einmal gewaehlt, bleibt eine Nummer, wie sie ist."""

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed
        self._plan = []  # (Start-Halbtakt, Bewegung, Variante, Platz vorher, Platz)
        self.style = "POP"

    def set_style(self, style: str) -> None:
        if style in STYLES:
            self.style = style

    def _roll(self, salt: int, number: int) -> float:
        return _hash(self._seed + salt, number)

    def _choose(self, number: int):
        recent = [entry[1] for entry in self._plan[-2:]]  # die letzten zwei Bewegungen
        here = self._plan[-1][4] if self._plan else HOME
        moves = [m for m in STYLES[self.style] if m not in recent] or list(STYLES[self.style])
        move = moves[int(self._roll(7, number) * len(moves)) % len(moves)]
        variant = VARIANTS[int(self._roll(11, number) * len(VARIANTS)) % len(VARIANTS)]
        place = here
        if self._roll(13, number) < 1 / 3:  # etwa jede dritte Nummer: an einen anderen Platz
            others = [p for p in PLACES if p != here]
            place = others[int(self._roll(17, number) * len(others)) % len(others)]
        return (number * PHRASE, move, variant, here, place)

    def routine_at(self, h: int):
        """(Bewegung, Variante, Halbtakt in der Nummer, Platz vorher, Platz) nach der Begruessung."""
        number = h // PHRASE
        while len(self._plan) <= number:
            self._plan.append(self._choose(len(self._plan)))
        start, move, variant, before, place = self._plan[number]
        return move, variant, h - start, before, place

    def frame(self, h: int, q: int = 0) -> list:
        b = new_buffer()
        if h < GREET:
            put_fig(b, HOME, Pz("F", "down", "wave" if h % 2 else "upout", "stand"))
            return b
        move, variant, k, before, place = self.routine_at(h - GREET)
        if before != place and k < WALK_HT:
            col = round(before + (place - before) * (k + q / 4 + 1) / (WALK_HT + 1))
            _walk(b, col, k, place > before)
            return b
        put_fig(b, place, pose_in(move, variant, k >> 1))
        return b

    def levels(self, h: int, q: int = 0) -> tuple:
        return FULL


def waiting_frame() -> list:
    """Vor der Musik und in Pausen: er steht in der Mitte und wartet."""
    b = new_buffer()
    put_fig(b, HOME, WAIT_POSE)
    return b
