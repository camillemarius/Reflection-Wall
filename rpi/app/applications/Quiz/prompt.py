PROMPT_TEMPLATE = """
Erstelle ein Quiz. Nicht schwere Fragen. Schweizer sollte die Antwort wissen.
Alle Antworten und Hinweise müssen zu 100% korrekt sein.
Frage nur nach gesichertem, seit Jahren unverändertem Wissen, das in jedem Lexikon gleich steht.
KEINE Fragen nach Zahlen, die sich ändern oder je nach Quelle abweichen (Einwohner, Fläche,
Rekorde, aktuelle Amtsträger, Preise). Bist du dir bei einer Frage nicht völlig sicher,
nimm eine andere.
WICHTIG:
Wiederhole KEINE dieser Fragen:
{previous_text}
Gib mir:
1. Eine Schätzfrage
2. Die richtige Antwort
3. Zwei Hinweise von schwer bis mittelleicht
Der letzte Hinweis darf die Antwort NICHT direkt verraten.
Jede Angabe (Frage, Lösung, Hinweise) höchstens 96 Zeichen.
Format:
FRAGE: ...
LÖSUNG: ...
HINWEIS1: ...
HINWEIS2: ...
"""

# Zweiter, unabhaengiger Durchgang: die KI prueft die fertige Frage wie ein Faktenpruefer.
CHECK_TEMPLATE = """
Du bist ein strenger Faktenprüfer für ein Quiz in der Schweiz.
Prüfe Frage, Lösung und Hinweise einzeln. Rechne nach und vergleiche mit gesichertem Wissen.
FRAGE: {frage}
LÖSUNG: {lösung}
HINWEIS1: {hinweis1}
HINWEIS2: {hinweis2}
Ist die Lösung eindeutig richtig, und stimmen beide Hinweise?
Antworte in der letzten Zeile nur mit URTEIL: JA oder URTEIL: NEIN.
Im Zweifel NEIN.
"""
