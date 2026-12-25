import pytest
from bausteine import phasen
from hypothesis import given
from hypothesis import strategies as st

from venus_grid_meter.ehz import Ehzmeldung
from venus_grid_meter.messwerte import Phase, Zaehlerstaende
from venus_grid_meter.netzzaehler import Netzstand, Netzzaehler, Quelle

STAENDE = Zaehlerstaende(bezug=1000, einspeisung=2000)


def frisch(leistung: float) -> Ehzmeldung:
    return Ehzmeldung(leistung=leistung, staende=None)


def gemeldet(stand: Netzstand | None) -> Netzstand:
    assert stand is not None
    return stand


def zaehler_mit_fuehrendem_ehz() -> Netzzaehler:
    """Letzte Messung beider Quellen bei Sekunde 0."""
    zaehler = Netzzaehler()
    zaehler.ehz_empfangen(0, frisch(100))
    zaehler.shelly_empfangen(0, phasen(10, 20, 30))
    return zaehler


def test_ehz_allein_verteilt_die_leistung_gleichmaessig() -> None:
    stand = gemeldet(Netzzaehler().ehz_empfangen(0, frisch(300)))

    assert stand.quelle is Quelle.EHZ
    assert stand.leistung == 300
    assert stand.phasen == (Phase(100), Phase(100), Phase(100))
    assert (stand.ehz_liefert, stand.shelly_liefert, stand.abweichung) == (True, False, None)


def test_shelly_liefert_die_phasen_und_der_ehz_die_summe() -> None:
    stand = gemeldet(zaehler_mit_fuehrendem_ehz().ehz_empfangen(1, frisch(90)))

    assert stand.leistung == 90
    assert stand.phasen == phasen(20, 30, 40)
    assert stand.shelly_liefert


def test_shelly_meldet_nichts_solange_der_ehz_fuehrt() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    assert zaehler.shelly_empfangen(2.5, phasen(1, 2, 3)) is None


def test_shelly_uebernimmt_sobald_der_ehz_veraltet_ist() -> None:
    stand = gemeldet(zaehler_mit_fuehrendem_ehz().shelly_empfangen(2.6, phasen(1, 2, 3)))

    assert stand.quelle is Quelle.SHELLY
    assert stand.leistung == 6
    assert stand.phasen == phasen(1, 2, 3)
    assert (stand.ehz_liefert, stand.shelly_liefert, stand.abweichung) == (False, True, None)


def test_sammelmeldungen_halten_einen_verschobenen_lesekopf_nicht_am_leben() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    for sekunde in range(1, 5):
        assert zaehler.ehz_empfangen(sekunde, Ehzmeldung(leistung=None, staende=STAENDE)) is None

    assert gemeldet(zaehler.shelly_empfangen(4, phasen(1, 2, 3))).quelle is Quelle.SHELLY


def test_kurze_luecke_ohne_wechsel_laesst_den_ehz_sofort_weiter_fuehren() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    assert gemeldet(zaehler.ehz_empfangen(4, frisch(5))).quelle is Quelle.EHZ


def test_ehz_fuehrt_erst_nach_zehn_lueckenlosen_sekunden_wieder() -> None:
    zaehler = Netzzaehler()
    zaehler.shelly_empfangen(100, phasen(1, 2, 3))
    for sekunde in range(100, 110):
        assert zaehler.ehz_empfangen(sekunde, frisch(7)) is None
        assert gemeldet(zaehler.shelly_empfangen(sekunde, phasen(1, 2, 3))).quelle is Quelle.SHELLY

    assert gemeldet(zaehler.ehz_empfangen(110, frisch(7))).quelle is Quelle.EHZ


def test_luecke_startet_die_zehn_sekunden_neu() -> None:
    zaehler = Netzzaehler()
    for sekunde in (0, 2, 4, 6, 9, 11):  # Zwischen 6 und 9 fehlt der Lesekopf zu lange.
        zaehler.shelly_empfangen(sekunde, phasen(1, 2, 3))
        assert zaehler.ehz_empfangen(sekunde, frisch(7)) is None


def test_ohne_shelly_uebernimmt_der_ehz_sofort() -> None:
    zaehler = Netzzaehler()
    zaehler.shelly_empfangen(0, phasen(1, 2, 3))
    assert zaehler.ehz_empfangen(2, frisch(7)) is None
    assert gemeldet(zaehler.ehz_empfangen(3, frisch(7))).quelle is Quelle.EHZ


def test_zaehlerstaende_bleiben_beim_wechsel_auf_den_shelly_stehen() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    zaehler.ehz_empfangen(1, Ehzmeldung(leistung=None, staende=STAENDE))

    assert gemeldet(zaehler.shelly_empfangen(60, phasen(1, 2, 3))).staende == STAENDE


def test_zaehlerstaende_ohne_sicht_auf_den_zaehler_zaehlen_nicht() -> None:
    """Direkt nach dem Start meldet Tasmota null."""
    zaehler = Netzzaehler()
    zaehler.ehz_empfangen(0, Ehzmeldung(leistung=None, staende=Zaehlerstaende(0, 0)))
    assert gemeldet(zaehler.ehz_empfangen(1, frisch(5))).staende is None


def test_leistung_und_zaehlerstaende_in_einer_meldung() -> None:
    """So kommen sie von der Web-API."""
    stand = gemeldet(Netzzaehler().ehz_empfangen(0, Ehzmeldung(leistung=5, staende=STAENDE)))
    assert (stand.leistung, stand.staende) == (5, STAENDE)


def test_verstummt_erst_nach_fuenf_sekunden_ohne_jede_quelle() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    assert not zaehler.ist_verstummt(5)
    assert zaehler.ist_verstummt(5.1)

    zaehler.shelly_empfangen(6, phasen(1, 2, 3))
    assert not zaehler.ist_verstummt(6)


def test_vor_der_ersten_messung_verstummt() -> None:
    assert Netzzaehler().ist_verstummt(0)


def test_abweichung_beginnt_beim_ersten_unterschied_und_folgt_langsam() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    assert gemeldet(zaehler.ehz_empfangen(1, frisch(0))).abweichung == 60
    assert gemeldet(zaehler.ehz_empfangen(2, frisch(-60))).abweichung == pytest.approx(61)


def test_abweichung_beginnt_nach_einem_ausfall_des_shelly_neu() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    zaehler.ehz_empfangen(1, frisch(0))
    assert gemeldet(zaehler.ehz_empfangen(3, frisch(0))).abweichung is None
    zaehler.shelly_empfangen(4, phasen(1, 1, 1))
    assert gemeldet(zaehler.ehz_empfangen(4, frisch(0))).abweichung == 3


def test_ohne_ehz_gibt_es_keine_abweichung() -> None:
    zaehler = zaehler_mit_fuehrendem_ehz()
    assert gemeldet(zaehler.ehz_empfangen(1, frisch(0))).abweichung == 60
    assert gemeldet(zaehler.shelly_empfangen(4, phasen(1, 2, 3))).abweichung is None


type Ereignis = tuple[float, bool, float]
EREIGNISSE = st.lists(st.tuples(st.floats(0, 6), st.booleans(), st.floats(-50_000, 50_000)), max_size=60)


@given(EREIGNISSE)
def test_gemeldet_wird_immer_genau_die_eben_empfangene_messung(ereignisse: list[Ereignis]) -> None:
    """Egal wie die Quellen ausfallen: Nie ein alter Wert, und die Phasen ergeben immer die Summe."""
    zaehler = Netzzaehler()
    jetzt = 0.0
    for pause, vom_ehz, leistung in ereignisse:
        jetzt += pause
        stand = (
            zaehler.ehz_empfangen(jetzt, frisch(leistung))
            if vom_ehz
            else zaehler.shelly_empfangen(jetzt, phasen(leistung, 0, 0))
        )
        if stand is not None:
            assert stand.leistung == leistung
            assert stand.quelle is (Quelle.EHZ if vom_ehz else Quelle.SHELLY)
            assert sum(phase.leistung for phase in stand.phasen) == pytest.approx(leistung, abs=1e-6)
            assert not zaehler.ist_verstummt(jetzt)


@given(EREIGNISSE)
def test_solange_eine_quelle_jede_sekunde_liefert_verstummt_der_zaehler_nie(ereignisse: list[Ereignis]) -> None:
    zaehler = Netzzaehler()
    for sekunde, (_, ehz_faellt_aus, leistung) in enumerate(ereignisse):
        if not ehz_faellt_aus:
            zaehler.ehz_empfangen(sekunde, frisch(leistung))
        zaehler.shelly_empfangen(sekunde, phasen(leistung, 0, 0))
        assert not zaehler.ist_verstummt(sekunde + 1)
