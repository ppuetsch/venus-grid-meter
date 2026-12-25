"""Letzter Wert einer Quelle und wie lange sie schon ohne Lücke liefert."""

type Sekunden = float
type Zeitpunkt = float
"""Aus time.monotonic(), damit ein Sprung der Uhr nichts auslöst."""

FRISCH_BIS: Sekunden = 2.5


class Messreihe[Wert]:
    def __init__(self) -> None:
        self._letzter: Wert | None = None
        self._empfangen_um: Zeitpunkt = 0
        self._lueckenlos_seit: Zeitpunkt = 0

    def aufnehmen(self, jetzt: Zeitpunkt, wert: Wert) -> None:
        if self.frischer_wert(jetzt) is None:
            self._lueckenlos_seit = jetzt
        self._letzter = wert
        self._empfangen_um = jetzt

    def frischer_wert(self, jetzt: Zeitpunkt) -> Wert | None:
        return self._letzter if jetzt - self._empfangen_um <= FRISCH_BIS else None

    def liefert_lueckenlos(self, jetzt: Zeitpunkt, dauer: Sekunden) -> bool:
        return self.frischer_wert(jetzt) is not None and jetzt - self._lueckenlos_seit >= dauer
