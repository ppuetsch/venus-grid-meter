"""Lässt Quellen und Entscheidung mitlaufen, ohne sich am D-Bus anzumelden. Venus merkt davon nichts.

PYTHONPATH=src python3 werkzeuge/mitlaufen.py /data/conf/venus-grid-meter.ini 60
"""

import json
import logging
import sys
from pathlib import Path
from queue import Empty, SimpleQueue
from time import monotonic

from venus_grid_meter.dbus_werte import dbus_werte
from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.ehz_empfang import ehz_empfang_starten
from venus_grid_meter.konfiguration import konfiguration_laden
from venus_grid_meter.messreihe import Sekunden
from venus_grid_meter.messwerte import Phasen
from venus_grid_meter.netzzaehler import Netzstand, Netzzaehler
from venus_grid_meter.shelly_abfrage import shelly_abfrage_starten

PRUEFABSTAND: Sekunden = 0.5

type Messungen = SimpleQueue[Ehzmeldung | Phasen]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    konfiguration = konfiguration_laden(Path(sys.argv[1]))
    messungen: Messungen = SimpleQueue()
    ehz_empfang_starten(konfiguration.broker, messungen.put)
    shelly_abfrage_starten(konfiguration.shelly_adresse, messungen.put)
    _mitschreiben(messungen, dauer=float(sys.argv[2]))


def _mitschreiben(messungen: Messungen, dauer: Sekunden) -> None:
    netzzaehler = Netzzaehler()
    begonnen_um = monotonic()
    while monotonic() - begonnen_um < dauer:
        stand = _naechster_stand(messungen, netzzaehler)
        zeit = {"t": round(monotonic() - begonnen_um, 2)}
        if stand is not None:
            print(json.dumps(zeit | dbus_werte(stand)), flush=True)
        elif netzzaehler.ist_verstummt(monotonic()):
            print(json.dumps(zeit | {"/Connected": None}), flush=True)


def _naechster_stand(messungen: Messungen, netzzaehler: Netzzaehler) -> Netzstand | None:
    try:
        messung = messungen.get(timeout=PRUEFABSTAND)
    except Empty:
        return None
    if isinstance(messung, Ehzmeldung):
        return netzzaehler.ehz_empfangen(monotonic(), messung)
    return netzzaehler.shelly_empfangen(monotonic(), messung)


if __name__ == "__main__":
    main()
