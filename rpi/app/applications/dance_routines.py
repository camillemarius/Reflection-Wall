# applications/dance_routines.py
# Tanz zur Musik (TANZ 3D mit Mikrofon): ein einzelner Taenzer, keine Zuschauer, kein BRAVO.
# Sechs Taenzer waren zu hektisch zum Zuschauen (Owner 2026-12-05: "einen Taenzer fast
# spannender"). Zuerst winkt er in der Mitte; danach folgt alle acht Schlaege eine neue Nummer:
# eine Bewegung, manchmal gespiegelt oder im halben Tempo, und ab und zu geht er vorher an einen
# anderen Platz (links, Mitte, rechts).
#
# Der Stil richtet sich nach der Musik. Ein Genre erkennt die Wand nicht wirklich; sie nimmt, was
# sie messen kann: das Tempo und wie viel vom Klang im Bass liegt.
#   RUHIG  unter 100 BPM: wiegen, Arme schwingen, Grundschritt, drehen, Windmuehle, Macarena
#   POP    100 bis 122 BPM: Grundschritt, Huefte, Disco, drehen, zeigen, schwingen, YMCA,
#          Macarena, Twist, Jubel
#   CLUB   ab 122 BPM mit viel Bass: pumpen, springen, Arme hoch, Huefte, Roboter, Bizeps,
#          Jubel, Windmuehle
#   ROCK   ab 122 BPM mit wenig Bass: Kicks, Headbangen, springen, Arme hoch, Windmuehle,
#          Charleston, Bizeps
from app.applications.dance_app import CHOREO, FULL, Pz, _hash, _walk, put_fig
from app.applications.dance_scenes import SCENES, WITH_DANCER
from app.driver.display.segments import new_buffer

PHRASE = 16          # Halbtakte je Nummer (acht Schlaege)
GREET = 8            # Begruessung: so lange winkt er in der Mitte
WALK_HT = 4          # so lange geht er an einen neuen Platz (zwei Schlaege)
PLACES = (6, 12, 18)
HOME = 12
WAIT_POSE = Pz("F", "down", "down", "stand")
SCENE_SHARE = 0.25   # etwa jede vierte Nummer ist ein Zwischenspiel (Flugzeug, Haus, Herz, ...)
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
    # Neu (Owner 2026-12-05: "etwas langweilig"), Bewegungen, die man wiedererkennt
    "ymca": [Pz("F", "upout", "upout", "wide")] * 2 + [Pz("F", "kopf", "kopf", "stand")] * 2
            + [Pz("F", "upout", "hip", "stand")] * 2 + [Pz("F", "up", "up", "wide")] * 2,
    "windmuehle": [Pz("F", la, ra, "wide") for la, ra in (
        ("up", "down"), ("upout", "downout"), ("out", "out"), ("downout", "upout"),
        ("down", "up"), ("downout", "upout"), ("out", "out"), ("upout", "downout"))],
    "roboter": [Pz("F", "roboter", "roboter", "stand"), Pz("F", "roboter", "down", "stand"),
                Pz("F", "down", "roboter", "stand"), Pz("F", "roboter", "roboter", "stand"),
                Pz("F", "vor", "vor", "stand"), Pz("F", "roboter", "roboter", "wide"),
                Pz("F", "roboter", "roboter", "squat", 1), Pz("F", "roboter", "roboter", "stand")],
    "bizeps": [Pz("F", "flex", "flex", "wide"), Pz("F", "down", "down", "stand"),
               Pz("F", "flex", "down", "kneeR"), Pz("F", "down", "flex", "kneeL"),
               Pz("F", "flex", "flex", "wide"), Pz("F", "hip", "hip", "stand"),
               Pz("F", "flex", "flex", "squat", 1), Pz("F", "up", "up", "wide")],
    "twist": [Pz("F", "out", "out", "twist"), Pz("F", "downout", "downout", "stand"),
              Pz("F", "out", "out", "twist"), Pz("F", "hip", "hip", "stand"),
              Pz("F", "cross", "cross", "twist"), Pz("F", "out", "out", "stand"),
              Pz("F", "up", "up", "twist"), Pz("F", "out", "out", "stand")],
    "charleston": _rep(Pz("F", "downout", "downout", "kickR"), Pz("F", "out", "out", "twist"),
                       Pz("F", "downout", "downout", "kickL"), Pz("F", "out", "out", "twist")),
    "jubel": [Pz("F", "up", "up", "wide"), Pz("F", "wave", "wave", "stand"),
              Pz("F", "upout", "upout", "wide"), Pz("F", "down", "down", "squat", 1),
              Pz("F", "up", "up", "wide"), Pz("F", "wave", "up", "stand"),
              Pz("F", "up", "wave", "stand"), Pz("F", "upout", "upout", "wide")],
    "macarena": [Pz("F", "vor", "down", "stand"), Pz("F", "vor", "vor", "stand"),
                 Pz("F", "kopf", "vor", "stand"), Pz("F", "kopf", "kopf", "stand"),
                 Pz("F", "cross", "cross", "stand"), Pz("F", "hip", "hip", "stand"),
                 Pz("F", "hip", "hip", "kneeL"), Pz("F", "up", "up", "wide")],
}

VARIANTS = ("normal", "spiegel", "langsam")

STYLES = {
    "RUHIG": ("wiegen", "schwingen", "grund", "drehen", "windmuehle", "macarena"),
    "POP": ("grund", "huefte", "disco", "drehen", "zeigen", "schwingen", "ymca", "macarena",
            "twist", "jubel"),
    "CLUB": ("pumpen", "springen", "arme_hoch", "huefte", "roboter", "bizeps", "jubel",
             "windmuehle"),
    "ROCK": ("kicks", "headbang", "springen", "arme_hoch", "windmuehle", "charleston", "bizeps"),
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
        # die letzten zwei Bewegungen (Zwischenspiele zaehlen nicht)
        recent = [e[1] for e in self._plan if not e[1].startswith("szene:")][-2:]
        here = self._plan[-1][4] if self._plan else HOME
        moves = [m for m in STYLES[self.style] if m not in recent] or list(STYLES[self.style])
        move = moves[int(self._roll(7, number) * len(moves)) % len(moves)]
        # Zwischenspiel: nie zweimal hintereinander, dieselbe Szene nicht in den letzten vier
        last_scenes = [e[1] for e in self._plan[-4:] if e[1].startswith("szene:")]
        prev_scene = bool(self._plan) and self._plan[-1][1].startswith("szene:")
        if number > 0 and not prev_scene and self._roll(19, number) < SCENE_SHARE:
            scenes = [n for n in SCENES if "szene:" + n not in last_scenes]
            scene = scenes[int(self._roll(23, number) * len(scenes)) % len(scenes)]
            return (number * PHRASE, "szene:" + scene, move, here, here)  # er tanzt move dazu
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
        if move.startswith("szene:"):
            name = move[6:]
            dancer = None
            if name in WITH_DANCER:
                def dancer(buf, col, beat=k >> 1, mv=variant):
                    put_fig(buf, col, pose_in(mv, "normal", beat))
            SCENES[name](b, k, q, dancer)
            return b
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
