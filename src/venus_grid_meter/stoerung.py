"""Protokolliert Störungen einer Quelle nur beim Wechsel, nicht im Sekundentakt."""

import logging


class Stoerungsprotokoll:
    def __init__(self, quelle: str) -> None:
        self._quelle = quelle
        self._ist_gestoert = False

    def gestoert(self, fehler: Exception) -> None:
        if not self._ist_gestoert:
            logging.warning("%s gestört: %s: %s", self._quelle, type(fehler).__name__, fehler)
        self._ist_gestoert = True

    def in_ordnung(self) -> None:
        if self._ist_gestoert:
            logging.info("%s liefert wieder", self._quelle)
        self._ist_gestoert = False
