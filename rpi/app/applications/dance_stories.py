# applications/dance_stories.py
# Weitere Zwischenspiele fuer TANZ 3D: Geschichten, in denen er sich das Buehnenbild aufbaut,
# etwas erlebt und es wieder abbaut (Owner 2026-12-05: "wie eine Geschichte erzaehlt ... sei
# wirklich kreativ"). Jede dauert SCENE_LEN Halbtakte; k = Halbtakt, q = Viertel, f = k + q/4.
from app.applications.dance_app import HEAD, T_IDLE, T_UP, Pz, put_fig
from app.applications.dance_scenes import (
    BALL, BOX, BS, D, DPB, FULL_CELL, G, OFF_RIGHT, SCENE_LEN, SL, WORDS, _lerp, _on_beat,
    _put, _pushing, _text, _walking,
)
from app.driver.display.ascii_map import ASCII_16SEG
from app.driver.display.segments import (
    A, B, C, COLS, E, F, G1, G2, H, I, J, K, L, M, new_buffer,
)
from app.driver.display.text_layout import ROWS

STAR = ASCII_16SEG["*"]


def _fig_rows(b, col, pose, dy=0, rows=range(ROWS)):
    """Figur um dy Zeilen verschoben (negativ = hoeher); nur die Zeilen rows des Bildes."""
    tmp = new_buffer()
    put_fig(tmp, col, pose)
    for r in range(ROWS):
        rr = r + dy
        if 0 <= rr < ROWS and rr in rows:
            for c in range(COLS):
                if tmp[r * COLS + c]:
                    b[rr * COLS + c] |= tmp[r * COLS + c]


def _wave(b, col, k):
    put_fig(b, col, Pz("F", "down", "wave" if k % 2 else "upout", "stand"))


def _side(p):
    """Rechts von ihm ist Platz (1) oder links (-1)."""
    return 1 if p <= 12 else -1


# --- Baum ---------------------------------------------------------------------------------------

def _tree(b, tc, grown):
    if grown >= 1:
        _put(b, 3, tc, I | L)
    if grown >= 2:
        _put(b, 2, tc, I | L)
    if grown == 3:
        _put(b, 1, tc, BOX)
    if grown >= 4:
        _put(b, 0, tc - 1, SL)
        _put(b, 0, tc, A | I)
        _put(b, 0, tc + 1, BS)
        _put(b, 1, tc - 1, BS)
        _put(b, 1, tc, D | G | I | L)
        _put(b, 1, tc + 1, SL)


def baum(b, k, q, stage):
    f, p = k + q / 4, stage.place
    side = _side(p)
    tc = p + 5 * side                           # der Baum neben ihm
    if f < 4:                                   # er kniet sich hin und pflanzt
        put_fig(b, p, Pz("F", "down", "down", "squat", 1))
        if f >= 2:
            _put(b, 3, tc, ASCII_16SEG["."])
    elif f < 14:                                # der Baum waechst im Takt, er staunt
        _tree(b, tc, min(4, 1 + int((f - 4) / 2)))
        put_fig(b, p, Pz("F", "upout", "upout", "stand") if k % 2 else Pz("F", "out", "out", "stand"))
    elif f < 24:                                # er tanzt, Blaetter fallen im Takt
        _tree(b, tc, 4)
        stage.dance(b, p)
        _put(b, 2 + k % 2, tc + (2 if (k // 2) % 2 else -2), ASCII_16SEG["."])
    elif f < 27:                                # ein Apfel faellt ihm auf den Kopf
        _tree(b, tc, 4)
        x = _lerp(tc - side, p + side, (f - 24) / 3)
        _put(b, min(1, int(f - 24)), x, BALL)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 29:
        _tree(b, tc, 4)
        put_fig(b, p, Pz("F", "up", "up", "wide"))  # aua
    else:                                       # Herbst: die Krone faellt, der Stamm vergeht
        _tree(b, tc, 2 if f < 30.5 else 1)
        for dc in (-1, 1):
            _put(b, 3, tc + dc, ASCII_16SEG["."])
        _wave(b, p, k)


# --- Regen --------------------------------------------------------------------------------------

def _cloud(b, c, avoid=()):
    for x in range(c, c + 5):
        if x in avoid:
            continue
        m = A | D | (E | F if x == c else 0) | (B | C if x == c + 4 else 0)
        _put(b, 0, x, m)


def regen(b, k, q, stage):
    f, p = k + q / 4, stage.place
    near = range(p - 1, p + 2)
    if f < 6:                                   # Wolken ziehen auf, er schaut hoch
        x = _lerp(24, 2, f / 6)
        _cloud(b, x, near)
        _cloud(b, x + 11, near)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 22:                                # Regen, er tanzt unter dem Schirm
        _cloud(b, 2, near)
        _cloud(b, 13, near)
        t = k * 4 + q
        for col in range(1, COLS, 3):
            if col in near:
                continue
            row = 1 + (t // 2 + col) % 3
            _put(b, row, col, I if t % 2 else L)
        _put(b, 0, p - 1, SL)
        _put(b, 0, p, A)
        _put(b, 0, p + 1, BS)
        # eine Hand haelt den Schirm, mit der anderen und den Beinen tanzt er
        put_fig(b, p, Pz("F", "up", "downout", "kneeR") if (k // 2) % 2 else Pz("F", "up", "out", "stand"))
    elif f < 26:                                # die Wolken ziehen ab, die Sonne geht auf
        x = _lerp(2, -14, (f - 22) / 4)
        _cloud(b, x, near)
        _cloud(b, x + 11, near)
        _sun(b, 20, max(0, 3 - int(f - 22)), False)
        _put(b, 0, p - 1, SL)
        _put(b, 0, p, A)
        _put(b, 0, p + 1, BS)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    else:                                       # Sonne, er jubelt
        _sun(b, 20, 0, _on_beat(k))
        put_fig(b, p, Pz("F", "up", "up", "wide") if _on_beat(k) else Pz("F", "upout", "upout", "stand"))


# --- Disco --------------------------------------------------------------------------------------

SPARKS = ((0, 2), (1, 5), (2, 1), (0, 9), (1, 15), (2, 21), (0, 19), (3, 4), (1, 22), (2, 16),
          (0, 7), (3, 20))


def disco(b, k, q, stage):
    f, p = k + q / 4, stage.place
    me = 6 if p <= 12 else 18
    if f < 6:                                   # die Kugel senkt sich an der Schnur
        drop = min(1, int(f / 3))
        if drop:
            _put(b, 0, 12, I | L)
        _put(b, drop, 12, BOX | G)
        _walking(b, p, me, f, 0, 6) if p != me else put_fig(b, me, Pz("F", "upout", "down", "stand"))
    elif f < 26:                                # sie dreht sich, Lichtpunkte im Takt
        _put(b, 0, 12, I | L)
        _put(b, 1, 12, BOX | (G if k % 2 else I | L))
        if _on_beat(k) or q < 2:
            n = k // 2
            for i in range(4):
                row, col = SPARKS[(n * 4 + i) % len(SPARKS)]
                if abs(col - me) > 1 and col != 12:
                    _put(b, row, col, DPB if (n + i) % 2 else STAR)
        stage.dance(b, me)
    else:                                       # sie faehrt hoch, er verbeugt sich
        if f < 29:
            _put(b, 0, 12, BOX | G)
        put_fig(b, me, Pz("F", "down", "down", "squat", 1) if f < 30 else Pz("F", "out", "out", "stand"))


# --- Auto ---------------------------------------------------------------------------------------

def _car(b, x, light):
    _put(b, 2, x + 1, SL | D)
    _put(b, 2, x + 2, A | D | I)
    _put(b, 2, x + 3, BS | D)
    _put(b, 3, x, E | F | A | D)
    _put(b, 3, x + 1, BOX)
    _put(b, 3, x + 2, A | D)
    _put(b, 3, x + 3, BOX)
    _put(b, 3, x + 4, B | C | A | D | (DPB if light else 0))
    if light:
        _put(b, 3, x + 5, G1)


def auto(b, k, q, stage):
    f, p = k + q / 4, stage.place
    park = 6
    if f < 4:                                   # er geht links hinaus
        _walking(b, p, -3, f, 0, 4)
    elif f < 12:                                # und faehrt mit dem Auto vor
        _car(b, _lerp(-6, park, (f - 4) / 8), False)
    elif f < 14:                                # steigt aus
        _car(b, park, False)
        _walking(b, park + 5, park + 9, f, 12, 14)
    elif f < 26:                                # tanzt, die Scheinwerfer blinken, er hupt
        _car(b, park, _on_beat(k))
        if 16 <= f < 18 or 20 <= f < 22:
            _text(b, 0, park + 1, "TUT")
        stage.dance(b, park + 9)
    elif f < 28:                                # steigt wieder ein
        _car(b, park, False)
        _walking(b, park + 9, park + 5, f, 26, 28)
    else:                                       # und faehrt rechts davon
        _car(b, _lerp(park, 26, (f - 28) / 4), True)


# --- Zug ----------------------------------------------------------------------------------------

def _loco(b, x, k, q):
    _put(b, 3, x, E | F | A | D)
    _put(b, 3, x + 1, A | D)
    _put(b, 3, x + 2, A | D)
    _put(b, 3, x + 3, B | C | A | D)
    _put(b, 2, x + 1, I | L)                    # Kamin
    _put(b, 2, x + 3, BOX)                      # Fuehrerhaus
    puff = (k * 4 + q) // 2 % 3                 # Dampf steigt
    _put(b, 1 - min(1, puff), x + 1 + puff, ASCII_16SEG["."] if puff else BALL)


def _wagon(b, x, letter):
    _put(b, 2, x, E | F | A)
    _put(b, 2, x + 1, A | ASCII_16SEG.get(letter, 0))
    _put(b, 2, x + 2, B | C | A)
    _put(b, 3, x, E | F | D)
    _put(b, 3, x + 1, D)
    _put(b, 3, x + 2, B | C | D)
    _put(b, 3, x - 1, G)                        # Kupplung


def zug(b, k, q, stage):
    f, p = k + q / 4, stage.place
    x = _lerp(24, -24, f / SCENE_LEN)           # Lok vorne links, die Wagen dahinter
    word = "TANZ"
    _loco(b, x, k, q)
    wagons = [x + 5 + 4 * i for i in range(4)]
    for w, letter in zip(wagons, word):
        _wagon(b, w, letter)
    last = wagons[-1]
    if last + 1 <= p:                           # er ist aufgesprungen und faehrt mit
        _put(b, 1, last + 1, T_UP if k % 2 else T_IDLE)
        return
    covered = x - 1 <= p + 1 and p - 1 <= last + 3
    pose = Pz("F", "down", "wave" if k % 2 else "upout", "stand")
    _fig_rows(b, p, pose, rows=(0, 1) if covered else range(ROWS))  # hinter dem Zug


# --- Seilspringen -------------------------------------------------------------------------------

def seil(b, k, q, stage):
    f, p = k + q / 4, stage.place
    me, l, r = 12, 7, 17
    if f < 6:                                   # zwei Pfosten wachsen, er geht in die Mitte
        top = 3 - min(2, int(f / 2))
        for row in range(top, 4):
            _put(b, row, l, I | L)
            _put(b, row, r, I | L)
        if p != me:
            _walking(b, p, me, f, 0, 6)
        else:
            put_fig(b, me, Pz("F", "down", "down", "stand"))
        return
    if f >= 26:                                 # sie versinken, er verbeugt sich
        top = 1 + min(2, int((f - 26) / 2))
        for row in range(top, 4):
            _put(b, row, l, I | L)
            _put(b, row, r, I | L)
        put_fig(b, me, Pz("F", "down", "down", "squat", 1))
        return
    for row in (1, 2, 3):
        _put(b, row, l, I | L)
        _put(b, row, r, I | L)
    phase = (k * 4 + q) % 8                     # eine Runde je Schlag
    if phase < 2:                               # oben
        _put(b, 0, l + 1, SL)
        for c in range(l + 2, r - 1):
            _put(b, 0, c, A)
        _put(b, 0, r - 1, BS)
    elif phase < 4:                             # vorne
        for c in range(l + 1, r):
            _put(b, 2, c, G)
    elif phase < 6:                             # unten: er springt
        for c in range(l + 1, r):
            _put(b, 3, c, D)
    else:                                       # hinten
        for c in range(l + 1, r):
            _put(b, 1, c, G)
    jump = 4 <= phase < 6                       # Beine angezogen, das Seil laeuft darunter durch
    put_fig(b, me, Pz("F", "up", "up", "squat") if jump else Pz("F", "out", "out", "stand"))


# --- Ball ---------------------------------------------------------------------------------------

def ball(b, k, q, stage):
    f, p = k + q / 4, stage.place
    side = _side(p)
    if f < 6:                                   # ein Ball rollt heran
        _put(b, 3, _lerp(p - 12 * side, p - 2 * side, f / 6), BALL)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 22:                                # er jongliert im Takt
        up = (k * 4 + q) % 8                    # 0..7: Fuss, hoch, Kopf, runter
        row = (3, 2, 1, 0, 0, 1, 2, 3)[up]
        _put(b, row, p + 2 * side, BALL)
        legs = ("kickR" if side > 0 else "kickL") if up in (0, 7) else "stand"
        put_fig(b, p, Pz("F", "out", "out", legs))
    elif f < 24:                                # Schuss!
        t = (f - 22) / 2
        _put(b, _lerp(3, 0, t), _lerp(p + 2 * side, p + 12 * side, t), BALL)
        put_fig(b, p, Pz("F", "out", "out", "kickR" if side > 0 else "kickL"))
    else:                                       # TOR blinkt, er jubelt
        if _on_beat(k) and f < 31:
            _text(b, 1, 10 + 7 * side, "TOR")
        put_fig(b, p, Pz("F", "up", "up", "wide") if _on_beat(k) else Pz("F", "wave", "wave", "stand"))


# --- Nacht --------------------------------------------------------------------------------------

NIGHT_STARS = ((0, 3), (1, 8), (0, 15), (1, 20), (0, 11), (1, 1), (0, 22), (1, 14))


def _lying(b, p):
    _put(b, 3, p - 1, HEAD["B"])
    _put(b, 3, p, G | A)
    _put(b, 3, p + 1, G)
    _put(b, 3, p + 2, SL)


def nacht(b, k, q, stage):
    f, p = k + q / 4, stage.place
    sun_col = 20 if p < 16 else 3
    if f < 6:                                   # die Sonne geht unter
        _sun(b, sun_col, min(3, int(f / 1.5)), False)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 10:                                # Sterne, der Mond, er legt sich hin
        for row, col in NIGHT_STARS[:int(f - 5)]:
            if abs(col - p) > 2:
                _put(b, row, col, STAR)
        if f < 8:
            put_fig(b, p, Pz("F", "upout", "upout", "squat", 1))
        else:
            _lying(b, p)
    elif f < 24:                                # er schlaeft, die Sterne funkeln
        for i, (row, col) in enumerate(NIGHT_STARS):
            if abs(col - p) > 2:
                _put(b, row, col, STAR if (i + k // 2) % 2 else ASCII_16SEG["."])
        _lying(b, p)
        z = (k * 4 + q) // 4 % 3                # Z steigen auf
        _put(b, 2 - z, p + 2 + z, ASCII_16SEG["Z"])
    elif f < 28:                                # Morgen: die Sonne geht auf
        _sun(b, sun_col, max(0, 3 - int(f - 24)), False)
        _lying(b, p)
    else:                                       # er steht auf und streckt sich
        _sun(b, sun_col, 0, _on_beat(k))
        put_fig(b, p, Pz("F", "up", "up", "wide") if f < 30 else Pz("F", "upout", "upout", "stand"))


def _sun(b, c, row, shine):
    _put(b, row, c, BOX)
    if shine:
        _put(b, row, c - 1, G2)
        _put(b, row, c + 1, G1)
        if row + 1 < ROWS:
            _put(b, row + 1, c, I)
            _put(b, row + 1, c - 1, J)
            _put(b, row + 1, c + 1, H)


# --- UFO ----------------------------------------------------------------------------------------

def _ufo(b, c, k, q):
    _put(b, 0, c, SL)
    _put(b, 0, c + 1, A)
    _put(b, 0, c + 2, BS)
    for i, x in enumerate(range(c - 1, c + 4)):
        _put(b, 1, x, A | D | (ASCII_16SEG["."] if (i + k * 4 + q) % 3 == 0 else 0))


def ufo(b, k, q, stage):
    f, p = k + q / 4, stage.place
    if f < 8:                                   # das UFO kommt, er zeigt hoch
        _ufo(b, _lerp(26, p - 1, f / 8), k, q)
        put_fig(b, p, Pz("F", "down", "upout", "stand"))
    elif f < 16:                                # Lichtstrahl, er wird hochgezogen
        _ufo(b, p - 1, k, q)
        beam = I if (k * 4 + q) % 2 else L
        for row in (2, 3):
            _put(b, row, p - 2, beam)
            _put(b, row, p + 2, beam)
        dy = 0 if f < 12 else -int(f - 11)
        _fig_rows(b, p, Pz("F", "up", "up", "wide"), dy=dy, rows=range(2, ROWS))
    elif f < 20:                                # das UFO fliegt mit ihm davon
        _ufo(b, _lerp(p - 1, -6, (f - 16) / 4), k, q)
    elif f < 28:                                # er schwebt am Fallschirm zurueck
        dy = _lerp(-3, 0, (f - 20) / 8)
        if dy < 0:                              # der Schirm oben, er haengt darunter
            _put(b, 0, p - 1, SL)
            _put(b, 0, p, A)
            _put(b, 0, p + 1, BS)
            _fig_rows(b, p, Pz("F", "up", "up", "pass"), dy=dy, rows=range(1, ROWS))
        else:
            put_fig(b, p, Pz("F", "down", "down", "squat", 1))  # gelandet
    else:                                       # gelandet, er tanzt
        stage.dance(b, p)


# --- Schneemann ---------------------------------------------------------------------------------

def _snowman(b, sc, parts, wave_k=None):
    if parts >= 1:
        _put(b, 3, sc, BOX | G)
    if parts >= 2:
        _put(b, 2, sc, BOX)
    if parts >= 3:
        _put(b, 1, sc, BALL)
    if parts >= 4:
        _put(b, 0, sc, G | E | F | B | C | A)   # Hut
    if wave_k is not None and parts >= 2:
        _put(b, 2, sc - 1, SL if wave_k % 2 else G)
        _put(b, 2, sc + 1, BS if wave_k % 2 else G)


def schneemann(b, k, q, stage):
    f, p = k + q / 4, stage.place
    side = _side(p)
    sc = p + 5 * side
    if f < 12:                                  # er baut ihn Kugel fuer Kugel
        _snowman(b, sc, int(f / 2.5))
        _pushing(b, p, k, right=side > 0) if k % 2 else put_fig(b, p, Pz("F", "out", "out", "stand"))
    elif f < 24:                                # er tanzt, der Schneemann winkt mit
        _snowman(b, sc, 4, wave_k=k)
        stage.dance(b, p)
    elif f < 30:                                # er schmilzt
        left = 4 - int((f - 24) / 1.5)
        _snowman(b, sc, max(0, left))
        if left <= 1:
            for dc in (-1, 0, 1):
                _put(b, 3, sc + dc, D)
        _wave(b, p, k)
    else:                                       # nur eine Pfuetze
        _put(b, 3, sc, D)
        put_fig(b, p, Pz("F", "down", "down", "stand"))


# --- Lagerfeuer ---------------------------------------------------------------------------------

def feuer(b, k, q, stage):
    f, p = k + q / 4, stage.place
    side = _side(p)
    fc = p + 4 * side
    logs = f >= 2
    if logs:
        _put(b, 3, fc, SL | BS)
    if f < 6:                                   # er legt Holz und zuendet es an
        put_fig(b, p, Pz("F", "down", "down", "squat", 1) if k % 2 else Pz("F", "out", "out", "stand"))
        if f >= 4:
            _put(b, 2, fc, ASCII_16SEG["."])
    elif f < 26:                                # die Flammen lodern im Takt, er waermt sich
        t = k * 4 + q
        _put(b, 2, fc, I | K | M if t % 2 else I | H | J)
        if _on_beat(k):
            _put(b, 1, fc, I | L)
        _put(b, 1 - (t // 4) % 2, fc + (1 if (t // 8) % 2 else -1), ASCII_16SEG["."])
        put_fig(b, p, Pz("F", "out", "out", "squat", 1) if (k // 2) % 2 else Pz("F", "out", "out", "stand"))
    else:                                       # das Feuer geht aus, Rauch steigt
        if f < 28:
            _put(b, 2, fc, I)
        _put(b, max(0, 2 - int(f - 26) // 2), fc, ASCII_16SEG["."])
        _wave(b, p, k)


# --- Gitarre ------------------------------------------------------------------------------------

def gitarre(b, k, q, stage):
    f, p = k + q / 4, stage.place
    if f < 4:                                   # sie liegt da, er hebt sie auf
        _put(b, 3, p + 2, BOX)
        _put(b, 3, p + 3, G)
        _put(b, 3, p + 4, G)
        put_fig(b, p, Pz("F", "down", "down", "squat", 1) if f >= 2 else Pz("F", "down", "down", "stand"))
        return
    _put(b, 2, p - 1, BOX)                      # Korpus
    _put(b, 1, p - 2, BS)                       # Hals
    if f < 28:                                  # er spielt, Toene steigen auf
        strum = _on_beat(k)
        put_fig(b, p, Pz("F", "out", "downout" if strum else "hip", "wide"))
        t = (k * 4 + q) // 2
        for i in range(2):
            row = 1 - ((t + i * 3) % 6) // 3
            col = p + 2 + (t + i * 2) % 5
            if col < COLS:
                _put(b, row, col, ASCII_16SEG["."] if (t + i) % 2 else STAR)
    else:                                       # Verbeugung
        put_fig(b, p, Pz("F", "out", "down", "squat", 1) if f < 30 else Pz("F", "out", "upout", "stand"))


# --- Malen --------------------------------------------------------------------------------------

def malen(b, k, q, stage):
    f, p = k + q / 4, stage.place
    word = WORDS[stage.extra % len(WORDS)]
    cols = [12 - (3 * len(word) - 1) // 2 + 3 * i for i in range(len(word))]
    if f < 4:                                   # er geht nach links an den Anfang
        _walking(b, p, 0, f, 0, 4)
    elif f < 20:                                # und malt das Wort Buchstabe fuer Buchstabe
        x = _lerp(0, 23, (f - 4) / 16)
        for c, ch in zip(cols, word):
            if c < x - 1:
                _put(b, 1, c, ASCII_16SEG.get(ch, 0))
        put_fig(b, x, Pz("SR", "upfwd", "", "wide" if k % 2 else "pass"))  # mit dem Pinsel oben
    elif f < 28:                                # tanzt davor, das Wort leuchtet
        for c, ch in zip(cols, word):
            _put(b, 1, c, ASCII_16SEG.get(ch, 0))
        stage.dance(b, 22)
    else:                                       # es verschwindet Buchstabe fuer Buchstabe
        gone = int((f - 28) / 4 * len(word)) + 1
        for c, ch in list(zip(cols, word))[gone:]:
            _put(b, 1, c, ASCII_16SEG.get(ch, 0))
        _wave(b, 22, k)


# --- Hund ---------------------------------------------------------------------------------------

def _dog(b, x, up, right, stick=False):
    row = 3 - up
    head, tail = (x + 2, x) if right else (x, x + 2)
    _put(b, row - 1, head, BALL | A)
    _put(b, row - 1, tail, J if right else H)
    for c in range(x, x + 3):
        _put(b, row, c, A | (K | M if c != head else 0))
    if stick:
        _put(b, row - 1, head + (1 if right else -1), G)


def hund(b, k, q, stage):
    f, p = k + q / 4, stage.place
    side = _side(p)
    near = p + 3 * side if side > 0 else p - 5
    far = OFF_RIGHT if side > 0 else -6
    if f < 6:                                   # ein Hund rennt herbei
        _dog(b, _lerp(far, near, f / 6), 0, side < 0)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 8:                                 # er wirft ein Stoeckchen
        _dog(b, near, 0, side > 0)
        _put(b, 1, _lerp(p + 2 * side, p + 10 * side, (f - 6) / 2), G)
        put_fig(b, p, Pz("F", "down", "up", "stand") if side > 0 else Pz("F", "up", "down", "stand"))
    elif f < 14:                                # der Hund rennt hinterher
        _dog(b, _lerp(near, far, (f - 8) / 6), 0, side > 0)
        put_fig(b, p, Pz("F", "down", "down", "stand"))
    elif f < 20:                                # und bringt es zurueck
        _dog(b, _lerp(far, near, (f - 14) / 6), 0, side < 0, stick=True)
        put_fig(b, p, Pz("F", "out", "out", "stand"))
    elif f < 30:                                # beide tanzen, der Hund huepft im Takt
        _dog(b, near, 0 if _on_beat(k) else 1, side < 0)
        stage.dance(b, p)
    else:                                       # der Hund legt sich hin
        _dog(b, near, 0, side < 0)
        _wave(b, p, k)


STORIES = {
    "baum": baum, "regen": regen, "disco": disco, "auto": auto, "zug": zug, "seil": seil,
    "ball": ball, "nacht": nacht, "ufo": ufo, "schneemann": schneemann, "feuer": feuer,
    "gitarre": gitarre, "malen": malen, "hund": hund,
}
STORY_END = {
    "baum": lambda p: p, "regen": lambda p: p, "disco": lambda p: 6 if p <= 12 else 18,
    "auto": lambda p: 26, "zug": lambda p: -2, "seil": lambda p: 12, "ball": lambda p: p,
    "nacht": lambda p: p, "ufo": lambda p: p, "schneemann": lambda p: p, "feuer": lambda p: p,
    "gitarre": lambda p: p, "malen": lambda p: 22, "hund": lambda p: p,
}
