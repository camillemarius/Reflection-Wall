# applications/dance_scenes.py
# Zwischenspiele fuer TANZ 3D zur Musik: kleine Geschichten im Takt, in denen der Taenzer
# mitspielt. Nichts wird einfach eingeblendet (Owner 2026-12-05: "wie in das Buehnenbild
# hineingeschoben ... eine fluessige Geschichte"): Dinge kommen herein und gehen wieder.
# Jede Szene dauert SCENE_LEN Halbtakte (16 Schlaege); k = Halbtakt darin, q = Viertel (0..3).
#   haus      er geht hinaus, schiebt ein Haus herein, feiert daneben (Fenster im Takt),
#             schiebt es links hinaus und kommt danach von links zurueck
#   rakete    er schiebt eine Rakete herein, tritt zur Seite, 3 2 1, Start, Feuerwerk, Jubel
#   boxen     Lautsprecher fahren von beiden Seiten herein, pumpen im Takt, fahren hinaus
#   herz      ein Funke steigt aus seiner Hand, wird ein Herz, das schlaegt, und schwebt davon
#   flugzeug  er winkt, duckt sich, wenn es ueber ihn fliegt (Banner PARTY), winkt nach
#   boot      ein Boot segelt heran, er springt hinein und faehrt winkend davon
from dataclasses import dataclass
from typing import Callable

from app.applications.dance_app import T_IDLE, T_UP, Pz, _walk, put_fig
from app.driver.display.ascii_map import ASCII_16SEG
from app.driver.display.segments import (
    A, B, C, COLS, D1, D2, DPB, E, F, G1, G2, H, I, J, K, L, M,
)
from app.driver.display.text_layout import ROWS

SCENE_LEN = 32
SL, BS = K | J, H | M          # Schraegstrich / und \
BOX = A | B | C | D1 | D2 | E | F
FULL_CELL = 0xFFFF & ~DPB
D = D1 | D2
G = G1 | G2
OFF_RIGHT = 27                 # knapp rechts neben der Buehne
BANNERS = ("PARTY", "HALLO", "TANZ", "MUSIK", "LIEBE", "FREUDE")
WORDS = ("TANZEN", "HALLO", "PARTY", "MUSIK", "FREUDE", "LACHEN", "SONNE")
BALL = G | C | D1 | D2 | E     # kleiner Ball o


@dataclass
class Stage:
    place: int                                  # wo er zu Beginn der Szene steht
    dance: Callable                             # dance(buf, col): seine Bewegung im Takt
    extra: int = 0                              # waehlt Varianten (Banner, Wort, ...)


def _put(b, row, col, mask):
    if 0 <= row < ROWS and 0 <= col < COLS:
        b[row * COLS + col] |= mask


def _text(b, row, col, text):
    for i, ch in enumerate(text):
        _put(b, row, col + i, ASCII_16SEG.get(ch, 0))


def _lerp(a: float, b: float, t: float) -> int:
    t = min(max(t, 0.0), 1.0)
    return int(round(a + (b - a) * t))


def _on_beat(k: int) -> bool:
    return k % 2 == 0


def _walking(b, frm, to, f, f0, f1):
    """Geht zwischen f0 und f1 (Halbtakte) von frm nach to."""
    col = _lerp(frm, to, (f - f0) / (f1 - f0))
    _walk(b, col, int(f), to > frm)
    return col


def _pushing(b, col, k, right):
    """Schiebt mit vorgestreckten Armen (Seitenansicht)."""
    put_fig(b, col, Pz("SR" if right else "SL", "fwd", "fwd", "wide" if k % 2 else "pass"))


# --- Haus ---------------------------------------------------------------------------------------

def _house(b, x, party, k):
    _put(b, 1, x, SL)
    _put(b, 0, x + 1, SL)
    _put(b, 0, x + 2, A)
    _put(b, 0, x + 3, A)
    _put(b, 0, x + 4, BS)
    _put(b, 1, x + 5, BS)
    for col in range(x, x + 6):
        _put(b, 1, col, D)
        _put(b, 3, col, D)
    for row in (2, 3):
        _put(b, row, x, E | F)
        _put(b, row, x + 5, B | C)
    for i, col in enumerate((x + 1, x + 2, x + 3, x + 4)):
        lit = party and _on_beat(k) and (i + k // 2) % 2 == 0
        _put(b, 2, col, FULL_CELL if lit else BOX)
    _put(b, 3, x + 2, E | F | A)                # Tuer
    _put(b, 3, x + 3, B | C | A)


def haus(b, k, q, stage):
    f = k + q / 4
    if f < 4:                                   # geht rechts von der Buehne
        _walking(b, stage.place, OFF_RIGHT, f, 0, 4)
    elif f < 14:                                # schiebt das Haus herein (man sieht ihn ab x 17)
        x = _lerp(25, 12, (f - 4) / 10)
        _house(b, x, False, k)
        _pushing(b, x + 7, k, right=False)
    elif f < 24:                                # Party: Fenster im Takt, er tanzt daneben
        _house(b, 12, True, k)
        stage.dance(b, 20)
    else:                                       # schiebt es links hinaus
        x = _lerp(12, -7, (f - 24) / 8)
        _house(b, x, False, k)
        _pushing(b, x + 7, k, right=False)


# --- Rakete -------------------------------------------------------------------------------------

def _rocket(b, x, up, flame, k, q):
    rows = [r - up for r in range(4)]
    _put(b, rows[0], x, SL)
    _put(b, rows[0], x + 1, BS)
    _put(b, rows[1], x, E | F)
    _put(b, rows[1], x + 1, B | C)
    _put(b, rows[2], x, E | F | G)
    _put(b, rows[2], x + 1, B | C | G)
    _put(b, rows[3], x, BS | D)
    _put(b, rows[3], x + 1, SL | D)
    if flame:
        m = I | L | K | M if (k * 4 + q) % 2 else I | L
        _put(b, rows[3] + 1, x, m)
        _put(b, rows[3] + 1, x + 1, m)


def rakete(b, k, q, stage):
    f = k + q / 4
    if f < 4:
        _walking(b, stage.place, OFF_RIGHT, f, 0, 4)
    elif f < 12:                                # schiebt die Rakete herein
        x = _lerp(25, 10, (f - 4) / 8)
        _rocket(b, x, 0, False, k, q)
        _pushing(b, x + 3, k, right=False)
    elif f < 14:                                # tritt zur Seite
        _rocket(b, 10, 0, False, k, q)
        _walking(b, 13, 18, f, 12, 14)
    elif f < 20:                                # 3 2 1, er zeigt auf die Rakete
        _rocket(b, 10, 0, f >= 18, k, q)
        _text(b, 1, 5, "321"[min(2, int(f - 14) // 2)])
        put_fig(b, 18, Pz("F", "out" if k % 2 else "upout", "down", "stand"))
    else:                                       # Start und Feuerwerk, er jubelt
        up = int(f - 20)
        if up < 6:
            _rocket(b, 10, up, True, k, q)
        if f >= 24 and _on_beat(k):
            spots = ((3, 0), (8, 1), (14, 0), (21, 0), (6, 2), (12, 1), (2, 1), (23, 1))
            n = (k - 24) // 2
            for col, row in spots[n % 4 * 2: n % 4 * 2 + 4]:
                _put(b, row, col, ASCII_16SEG["*"])
        cheer = Pz("F", "up", "up", "wide") if _on_beat(k) else Pz("F", "upout", "upout", "stand")
        put_fig(b, 18, cheer)


# --- Boxen --------------------------------------------------------------------------------------

def _box(b, c, pump):
    for row in range(4):
        _put(b, row, c, E | F)
        _put(b, row, c + 2, B | C)
    _put(b, 0, c + 1, A | DPB)
    _put(b, 3, c + 1, D)
    if pump:
        _put(b, 1, c + 1, BOX | G)
        _put(b, 2, c + 1, BOX)
    else:
        _put(b, 2, c + 1, G | I | L)


def boxen(b, k, q, stage):
    f = k + q / 4
    if f < 6:                                   # fahren herein, er geht in die Mitte
        _box(b, _lerp(-3, 2, f / 6), False)
        _box(b, _lerp(24, 19, f / 6), False)
        if stage.place != 12:
            _walking(b, stage.place, 12, f, 0, 6)
        else:
            put_fig(b, 12, Pz("F", "out", "out", "stand"))
    elif f < 26:                                # pumpen im Takt, er tanzt
        pump = _on_beat(k) and q < 2
        _box(b, 2, pump)
        _box(b, 19, pump)
        stage.dance(b, 12)
    else:                                       # fahren hinaus, er winkt
        _box(b, _lerp(2, -3, (f - 26) / 6), False)
        _box(b, _lerp(19, 24, (f - 26) / 6), False)
        put_fig(b, 12, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))


# --- Herz ---------------------------------------------------------------------------------------

def _heart(b, c, up, big):
    rows = [r - up for r in range(4)]
    for i, m in enumerate((SL, BS, SL, BS)):
        _put(b, rows[0], c + i, m)
    _put(b, rows[1], c, E | F)
    _put(b, rows[1], c + 3, B | C)
    _put(b, rows[2], c, BS)
    _put(b, rows[2], c + 3, SL)
    _put(b, rows[3], c + 1, BS)
    _put(b, rows[3], c + 2, SL)
    if big:
        for row in (rows[1], rows[2]):
            _put(b, row, c + 1, FULL_CELL)
            _put(b, row, c + 2, FULL_CELL)


def herz(b, k, q, stage):
    f = k + q / 4
    p = stage.place
    side = 1 if p <= 12 else -1
    hc = p + 4 if side > 0 else p - 7           # das Herz neben ihm
    if f < 6:                                   # ein Funke steigt aus seiner Hand
        hand = Pz("F", "down", "upout", "stand") if side > 0 else Pz("F", "upout", "down", "stand")
        put_fig(b, p, hand)
        _put(b, 3 - int(f / 2), p + 2 * side, ASCII_16SEG["*"])
    elif f < 26:                                # die Umrandung blinkt im Takt, er wiegt sich
        if _on_beat(k):
            _heart(b, hc, 0, False)
        stage.dance(b, p)
    else:                                       # es schwebt davon, er winkt nach
        _heart(b, hc, int((f - 26) / 1.5), False)
        put_fig(b, p, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))


# --- Flugzeug -----------------------------------------------------------------------------------

def flugzeug(b, k, q, stage):
    f = k + q / 4
    x = _lerp(-12, 26, f / SCENE_LEN)           # ueber die ganze Szene von links nach rechts
    _put(b, 0, x, B | C)                        # Leitwerk
    for c in range(x, x + 5):
        _put(b, 1, c, G)                        # Rumpf
    _put(b, 0, x + 2, SL)
    _put(b, 2, x + 2, BS)
    _put(b, 1, x + 5, ASCII_16SEG[">"])
    _put(b, 1, x + 6, I | L if (k * 4 + q) % 2 else G)
    _put(b, 1, x - 1, G)
    word = BANNERS[stage.extra % len(BANNERS)]
    _text(b, 1, x - 1 - len(word), word)
    p = stage.place
    if x - 2 - len(word) <= p + 1 and p - 1 <= x + 6:  # Flugzeug samt Banner ueber ihm: ducken
        put_fig(b, p, Pz("F", "down", "down", "squat", 1))
    else:
        put_fig(b, p, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))


# --- Boot ---------------------------------------------------------------------------------------

def _boat(b, x, up, passenger, k):
    hull = 2 - up
    _put(b, hull, x, BS)
    for col in range(x + 1, x + 4):
        _put(b, hull, col, D)
    _put(b, hull, x + 4, SL)
    _put(b, hull - 1, x + 2, I | L)
    _put(b, hull - 2, x + 2, I | L | A)
    _put(b, hull - 1, x + 3, F | E | H | M | D)
    if passenger:
        _put(b, hull - 1, x + 1, T_UP if k % 2 else T_IDLE)  # er winkt aus dem Boot


def boot(b, k, q, stage):
    f = k + q / 4
    p = stage.place
    stop = p - 6
    standing = f < 14
    for col in range(COLS):                     # Wellen ziehen vorbei
        if standing and p - 1 <= col <= p + 1:
            continue
        _put(b, 3, col, SL if (col + (k * 4 + q) // 2) % 2 else BS)
    bob = 0 if _on_beat(k) else 1
    if f < 12:                                  # das Boot segelt heran, er winkt
        _boat(b, _lerp(-6, stop, f / 12), bob, False, k)
        put_fig(b, p, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))
    elif f < 14:                                # er springt hinein
        _boat(b, stop, 0, False, k)
        put_fig(b, p - 1, Pz("SL", "up", "", "squat", 1) if f < 13 else Pz("SL", "up", "", "wide"))
    else:                                       # und faehrt winkend davon
        _boat(b, _lerp(stop, 26, (f - 14) / 18), bob, True, k)


SCENES = {
    "haus": haus,
    "rakete": rakete,
    "boxen": boxen,
    "herz": herz,
    "flugzeug": flugzeug,
    "boot": boot,
}

# Wo er nach der Szene ist: von dort geht er in der naechsten Nummer an seinen Platz
END_COL = {
    "haus": lambda p: -2,
    "rakete": lambda p: 18,
    "boxen": lambda p: 12,
    "herz": lambda p: p,
    "flugzeug": lambda p: p,
    "boot": lambda p: 26,
}

# Die Geschichten aus dance_stories gehoeren dazu (erst hier: sie nutzen die Bausteine oben)
from app.applications.dance_stories import STORIES, STORY_END  # noqa: E402

SCENES.update(STORIES)
END_COL.update(STORY_END)
