# applications/dance_scenes.py
# Zwischenspiele fuer TANZ 3D zur Musik (Owner 2026-12-05: "ein Haus, Flugzeug oder was auch
# immer"): kleine Bilder aus Segmenten, die sich im Takt bewegen. Jede Szene dauert eine Nummer
# (16 Halbtakte = acht Schlaege); k = Halbtakt darin, q = Viertel des Halbtakts (0..3).
#   flugzeug  fliegt ueber die Wand, der Propeller dreht, hinten ein Banner PARTY
#   haus      Hausparty: die Fenster leuchten abwechselnd im Takt, davor tanzt er
#   herz      ein grosses Herz schlaegt im Takt
#   rakete    Countdown 3 2 1, Start mit Flamme, dann Feuerwerk im Takt
#   boxen     zwei Lautsprecher pumpen im Takt, dazwischen pumpt er mit
#   boot      ein Segelboot schaukelt im Takt auf den Wellen
from app.driver.display.ascii_map import ASCII_16SEG
from app.driver.display.segments import (
    A, B, C, COLS, D1, D2, DPB, E, F, G1, G2, H, I, J, K, L, M,
)
from app.driver.display.text_layout import ROWS

SL, BS = K | J, H | M          # Schraegstrich / und \
BOX = A | B | C | D1 | D2 | E | F
FULL_CELL = 0xFFFF & ~DPB
D = D1 | D2
G = G1 | G2


def _put(b, row, col, mask):
    if 0 <= row < ROWS and 0 <= col < COLS:
        b[row * COLS + col] |= mask


def _text(b, row, col, text):
    for i, ch in enumerate(text):
        _put(b, row, col + i, ASCII_16SEG.get(ch, 0))


def _beat_on(k: int) -> bool:
    """Auf dem Schlag (erste Haelfte jedes Schlags)."""
    return k % 2 == 0


# --- Flugzeug ---------------------------------------------------------------------------------

def flugzeug(b, k, q, dancer=None):
    x = -12 + int((k + q / 4) * 38 / 16)        # von links ganz ueber die Wand hinaus
    _put(b, 1, x, B | C)                         # Seitenleitwerk
    for c in range(x, x + 5):
        _put(b, 2, c, G)                         # Rumpf
    _put(b, 1, x + 2, SL)                        # Fluegel oben
    _put(b, 3, x + 2, BS)                        # Fluegel unten
    _put(b, 2, x + 5, ASCII_16SEG[">"])          # Nase
    _put(b, 2, x + 6, I | L if (k * 4 + q) % 2 else G)  # Propeller dreht
    _put(b, 2, x - 1, G)                         # Seil
    _text(b, 2, x - 6, "PARTY")                  # Banner


# --- Haus -------------------------------------------------------------------------------------

def haus(b, k, q, dancer=None):
    c = 14                                       # Haus in den Spalten 14..19
    _put(b, 1, c, SL)
    _put(b, 0, c + 1, SL)
    _put(b, 0, c + 2, A)
    _put(b, 0, c + 3, A)
    _put(b, 0, c + 4, BS)
    _put(b, 1, c + 5, BS)
    for col in range(c, c + 6):
        _put(b, 1, col, D)                       # Dachkante
        _put(b, 3, col, D)                       # Boden
    for row in (2, 3):
        _put(b, row, c, E | F)
        _put(b, row, c + 5, B | C)
    windows = (c + 1, c + 2, c + 3, c + 4)
    beat = k // 2
    for i, col in enumerate(windows):
        lit = (i + beat) % 2 == 0                # abwechselnd im Takt
        _put(b, 2, col, FULL_CELL if lit and _beat_on(k) else BOX)
    _put(b, 3, c + 2, E | F | A)                 # Tuer
    _put(b, 3, c + 3, B | C | A)
    if dancer is not None:
        dancer(b, 7)


# --- Herz -------------------------------------------------------------------------------------

def herz(b, k, q, dancer=None):
    big = _beat_on(k) and q < 3                  # schlaegt auf dem Schlag
    c = 10                                       # Herz in den Spalten 10..13
    _put(b, 0, c, SL)
    _put(b, 0, c + 1, BS)
    _put(b, 0, c + 2, SL)
    _put(b, 0, c + 3, BS)
    _put(b, 1, c, E | F)
    _put(b, 1, c + 3, B | C)
    _put(b, 2, c, BS)
    _put(b, 2, c + 3, SL)
    _put(b, 3, c + 1, BS)
    _put(b, 3, c + 2, SL)
    if big:
        for row, cols in ((1, (c + 1, c + 2)), (2, (c + 1, c + 2))):
            for col in cols:
                _put(b, row, col, FULL_CELL)
        for side in (c - 2, c + 5):              # Schlag-Strahlen
            _put(b, 1, side, G)
    else:
        _put(b, 1, c + 1, G2)
        _put(b, 1, c + 2, G1)


# --- Rakete -----------------------------------------------------------------------------------

def rakete(b, k, q, dancer=None):
    c = 11
    if k < 6:                                    # Countdown, die Rakete steht
        up = 0
        _text(b, 1, 5, "321"[k // 2])
    else:
        up = int((k - 6) * 4 + q) // 4           # steigt eine Zeile je Halbtakt
    if up < 6:
        rows = [r - up for r in range(4)]
        _put(b, rows[0], c, SL)                  # Spitze
        _put(b, rows[0], c + 1, BS)
        _put(b, rows[1], c, E | F)               # Rumpf
        _put(b, rows[1], c + 1, B | C)
        _put(b, rows[2], c, E | F | G)
        _put(b, rows[2], c + 1, B | C | G)
        _put(b, rows[3], c, BS | D)              # Flossen
        _put(b, rows[3], c + 1, SL | D)
        if k >= 4:                               # Flamme flackert
            flame = I | L | K | M if (k * 4 + q) % 2 else I | L
            _put(b, rows[3] + 1, c, flame)
            _put(b, rows[3] + 1, c + 1, flame)
    if k >= 10 and _beat_on(k):                  # Feuerwerk im Takt
        burst = ((3, 0), (8, 1), (15, 0), (19, 2), (6, 2), (12, 1), (21, 0), (1, 1))
        n = (k - 10) // 2
        for col, row in burst[n % 4 * 2: n % 4 * 2 + 4]:
            _put(b, row, col, ASCII_16SEG["*"])


# --- Boxen ------------------------------------------------------------------------------------

def _box(b, c, pump):
    for row in range(4):
        _put(b, row, c, E | F)
        _put(b, row, c + 2, B | C)
    _put(b, 0, c + 1, A)
    _put(b, 3, c + 1, D)
    _put(b, 0, c + 1, DPB)                       # Hochtoener
    if pump:                                     # Membran gross
        _put(b, 1, c + 1, BOX | G)
        _put(b, 2, c + 1, BOX)
    else:
        _put(b, 2, c + 1, G | I | L)


def boxen(b, k, q, dancer=None):
    pump = _beat_on(k) and q < 2
    _box(b, 2, pump)
    _box(b, 19, pump)
    if dancer is not None:
        dancer(b, 12)


# --- Boot -------------------------------------------------------------------------------------

def boot(b, k, q, dancer=None):
    shift = (k * 4 + q) // 2
    for col in range(COLS):                      # Wellen ziehen vorbei
        _put(b, 3, col, SL if (col + shift) % 2 else BS)
    up = 0 if _beat_on(k) else 1                 # schaukelt im Takt
    x = 8 + (k // 4)                             # faehrt langsam nach rechts
    hull = 2 - up
    _put(b, hull, x, BS)
    for col in range(x + 1, x + 4):
        _put(b, hull, col, D)
    _put(b, hull, x + 4, SL)
    _put(b, hull - 1, x + 2, I | L)              # Mast
    _put(b, hull - 2, x + 2, I | L | A)          # Mast mit Wimpel
    _put(b, hull - 1, x + 3, F | E | H | M | D)  # Segel: Dreieck am Mast


SCENES = {
    "flugzeug": flugzeug,
    "haus": haus,
    "herz": herz,
    "rakete": rakete,
    "boxen": boxen,
    "boot": boot,
}
WITH_DANCER = ("haus", "boxen")
