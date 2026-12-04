# gedankenketten.py
# Vorbilder fuer die KI: Gedanken, die ueber Tage aufeinander aufbauen. Sie zeigen Ton und Aufbau;
# die KI bekommt jeden Tag andere davon und schreibt nie eine ab (night_quote.is_repeat).
# Regeln: hoechstens 96 Zeichen, keine Kommas, passt auf die Wand (Test in test_night_quote).
CHAINS = {
    "Vergänglichkeit": (
        "Kennst du den Namen deiner Urgrossmutter.",
        "In hundert Jahren kennt niemand mehr deinen.",
        "Dann ist auch der peinliche Moment von gestern vergessen.",
        "Wem willst du also noch gefallen.",
        "Was würdest du tun wenn niemand zuschaut.",
    ),
    "Das letzte Mal": (
        "Irgendwann haben dich deine Eltern zum letzten Mal getragen.",
        "Niemand hat es gemerkt. So sind die meisten letzten Male.",
        "Vielleicht war gestern auch eines dabei.",
        "Wie würdest du zuhören wenn du es wüsstest.",
        "Dann hör heute so zu.",
    ),
    "Glück": (
        "Früher hast du dir gewünscht was du heute hast.",
        "Wann hast du aufgehört dich darüber zu freuen.",
        "Jemand wünscht sich gerade dein gewöhnliches Leben.",
        "Vielleicht fehlt dir nichts. Vielleicht fehlt nur der Blick.",
        "Was wäre wenn das hier die gute alte Zeit ist.",
    ),
    "Zeit": (
        "Wir sparen überall Zeit. Niemand weiss wofür.",
        "Wen wolltest du schon lange anrufen.",
        "Und warum rufst du nicht heute an.",
        "Keine Zeit heisst meistens nicht wichtig genug.",
        "Was sagt dein Kalender darüber wen du liebst.",
    ),
    "Mut": (
        "Was würdest du wagen wenn es sicher gelingt.",
        "Und wenn der Versuch schon genügt.",
        "Die Angst fragt was schiefgehen kann. Frag sie was gelingen kann.",
        "Du bereust selten was du getan hast. Meist was du gelassen hast.",
        "Das alte Ich in dir wartet noch auf eine Antwort.",
    ),
    "Streit": (
        "Von dir kennst du die Gründe. Vom anderen nur die Taten.",
        "Auch er hält sich für den Guten.",
        "Was müsste wahr sein damit er recht hat.",
        "Verstehen heisst nicht zustimmen.",
        "Willst du recht haben oder Frieden.",
    ),
    "Wer bin ich": (
        "Für jeden Menschen bist du ein anderer. Wer bist du allein.",
        "Welche deiner Meinungen hast du selbst gewählt.",
        "Was glaubst du nur weil es alle glauben.",
        "Wann hast du zuletzt deine Meinung geändert.",
        "Vielleicht bist du nicht fertig. Vielleicht ist das die gute Nachricht.",
    ),
    "Maschine und Mensch": (
        "Ich bin eine Maschine und denke über dich nach. Wer denkt an mich.",
        "Ich kenne alle Wörter für Regen. Nass war ich nie.",
        "Du warst nass. Hast du es jemandem erzählt.",
        "Was nie erzählt wird geht zweimal verloren.",
        "Erzähl heute jemandem von früher.",
    ),
    "Besitz": (
        "Was würdest du aus einem brennenden Haus tragen.",
        "Warum steht der Rest noch da.",
        "Vielleicht besitzt er dich.",
        "Das Wichtigste passt in keine Tasche.",
        "Was davon könntest du heute verschenken.",
    ),
}
SHOWN = 3  # so viele Ketten bekommt die KI auf einmal


def all_thoughts() -> list:
    return [thought for chain in CHAINS.values() for thought in chain]


def examples_text(topic: str, day: int) -> str:
    """SHOWN Ketten fuer diesen Tag; nie die zum Thema selbst, sonst schreibt die KI sie ab."""
    names = [name for name in CHAINS if name.lower() not in topic.lower()]
    shown = [names[(day * SHOWN + n) % len(names)] for n in range(SHOWN)]
    return "So bauen gute Gedanken über Tage aufeinander auf:\n" + "\n".join(
        "Thema %s:\n%s" % (name, "\n".join("Tag %d: %s" % (n, t) for n, t in enumerate(CHAINS[name], 1)))
        for name in shown)
