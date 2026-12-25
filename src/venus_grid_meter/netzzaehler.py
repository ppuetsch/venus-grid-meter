"""Entscheidet, welche Quelle gilt. Ohne Ein- und Ausgabe, die Uhrzeit wird übergeben."""

from dataclasses import dataclass
from enum import StrEnum

from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.messreihe import Messreihe, Sekunden, Zeitpunkt
from venus_grid_meter.messwerte import Phase, Phasen, Watt, Zaehlerstaende

EHZ_FUEHRT_WIEDER_NACH: Sekunden = 10
"""Ein wackelnder Lesekopf soll nicht im Sekundentakt zwischen den Quellen umschalten."""
VERSTUMMT_NACH: Sekunden = 5
ANTEIL_DER_NEUEN_ABWEICHUNG = 1 / 60
"""Bei einer Messung je Sekunde wirkt das wie ein Mittel über etwa eine Minute."""


class Quelle(StrEnum):
    EHZ = "ehz"
    SHELLY = "shelly"


@dataclass(frozen=True)
class Netzstand:
    quelle: Quelle
    leistung: Watt
    phasen: Phasen
    staende: Zaehlerstaende | None
    ehz_liefert: bool
    shelly_liefert: bool
    abweichung: Watt | None
    """Geglättet, Shelly minus Haushaltszähler. None, solange nicht beide liefern."""


class Netzzaehler:
    """Der geeichte Zähler führt, der Shelly liefert die Phasenwerte und springt ein.

    Jede Messung der führenden Quelle ergibt genau einen Netzstand. Messungen der anderen Quelle werden nur gemerkt,
    sonst sähe die Regelung von Venus denselben Wert doppelt.
    """

    def __init__(self) -> None:
        self._ehz = Messreihe[Watt]()
        self._shelly = Messreihe[Phasen]()
        self._staende: Zaehlerstaende | None = None
        self._abweichung: Watt | None = None
        self._quelle: Quelle | None = None
        self._zuletzt_gemeldet: Zeitpunkt | None = None

    def ehz_empfangen(self, jetzt: Zeitpunkt, meldung: Ehzmeldung) -> Netzstand | None:
        if meldung.leistung is not None:
            self._ehz.aufnehmen(jetzt, meldung.leistung)
        if meldung.staende is not None:
            self._staende_merken(jetzt, meldung.staende)
        if meldung.leistung is None:
            return None
        self._abweichung_verfolgen(jetzt, meldung.leistung)
        if not self._ehz_fuehrt(jetzt):
            return None
        phasen = _phasen_mit_summe(meldung.leistung, self._shelly.frischer_wert(jetzt))
        return self._netzstand(jetzt, Quelle.EHZ, meldung.leistung, phasen)

    def shelly_empfangen(self, jetzt: Zeitpunkt, phasen: Phasen) -> Netzstand | None:
        self._shelly.aufnehmen(jetzt, phasen)
        if self._ehz_fuehrt(jetzt):
            return None
        return self._netzstand(jetzt, Quelle.SHELLY, _summe(phasen), phasen)

    def ist_verstummt(self, jetzt: Zeitpunkt) -> bool:
        """Ab dann muss der Zähler vom Bus. Ein stehender Wert ließe die Batterie voll laden oder entladen."""
        return self._zuletzt_gemeldet is None or jetzt - self._zuletzt_gemeldet > VERSTUMMT_NACH

    def _staende_merken(self, jetzt: Zeitpunkt, staende: Zaehlerstaende) -> None:
        """Nach einem Neustart meldet Tasmota null, bis der Lesekopf den Zähler zum ersten Mal gesehen hat."""
        lesekopf_sieht_den_zaehler = self._ehz.frischer_wert(jetzt) is not None
        if lesekopf_sieht_den_zaehler:
            self._staende = staende

    def _abweichung_verfolgen(self, jetzt: Zeitpunkt, ehz_leistung: Watt) -> None:
        phasen = self._shelly.frischer_wert(jetzt)
        if phasen is None:
            self._abweichung = None
            return
        neue = _summe(phasen) - ehz_leistung
        bisherige = neue if self._abweichung is None else self._abweichung
        self._abweichung = bisherige + (neue - bisherige) * ANTEIL_DER_NEUEN_ABWEICHUNG

    def _ehz_fuehrt(self, jetzt: Zeitpunkt) -> bool:
        if self._ehz.frischer_wert(jetzt) is None:
            return False
        fuehrte_schon = self._quelle is Quelle.EHZ
        ist_die_einzige = self._shelly.frischer_wert(jetzt) is None
        return fuehrte_schon or ist_die_einzige or self._ehz.liefert_lueckenlos(jetzt, EHZ_FUEHRT_WIEDER_NACH)

    def _netzstand(self, jetzt: Zeitpunkt, quelle: Quelle, leistung: Watt, phasen: Phasen) -> Netzstand:
        self._quelle = quelle
        self._zuletzt_gemeldet = jetzt
        ehz_liefert = self._ehz.frischer_wert(jetzt) is not None
        return Netzstand(
            quelle=quelle,
            leistung=leistung,
            phasen=phasen,
            staende=self._staende,
            ehz_liefert=ehz_liefert,
            shelly_liefert=self._shelly.frischer_wert(jetzt) is not None,
            abweichung=self._abweichung if ehz_liefert else None,
        )


def _phasen_mit_summe(leistung: Watt, gemessene: Phasen | None) -> Phasen:
    """Der Haushaltszähler kennt nur die Summe. Den Unterschied zum Shelly tragen alle Phasen gleich."""
    if gemessene is None:
        drittel = Phase(leistung / 3)
        return drittel, drittel, drittel
    korrektur = (leistung - _summe(gemessene)) / 3
    erste, zweite, dritte = gemessene
    return _korrigiert(erste, korrektur), _korrigiert(zweite, korrektur), _korrigiert(dritte, korrektur)


def _korrigiert(phase: Phase, korrektur: Watt) -> Phase:
    return Phase(phase.leistung + korrektur, phase.strom, phase.spannung)


def _summe(phasen: Phasen) -> Watt:
    return sum(phase.leistung for phase in phasen)
