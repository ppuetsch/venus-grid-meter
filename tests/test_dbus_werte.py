from bausteine import phasen

from venus_grid_meter.dbus_werte import dbus_werte
from venus_grid_meter.messwerte import Phase, Zaehlerstaende
from venus_grid_meter.netzzaehler import Netzstand, Quelle


def test_vollstaendiger_stand() -> None:
    stand = Netzstand(
        quelle=Quelle.EHZ,
        leistung=60.04,
        phasen=phasen(10.04, 20, 30),
        staende=Zaehlerstaende(bezug=1234.56784, einspeisung=7654.32194),
        ehz_liefert=True,
        shelly_liefert=True,
        abweichung=-10.4,
    )
    assert dbus_werte(stand) == {
        "/Ac/Power": 60.0,
        "/Ac/Energy/Forward": 1234.5678,
        "/Ac/Energy/Reverse": 7654.3219,
        "/Source": "ehz",
        "/Sources/Ehz/Online": 1,
        "/Sources/Shelly/Online": 1,
        "/Sources/Deviation": -10,
        "/Ac/L1/Power": 10.0,
        "/Ac/L1/Current": 1.0,
        "/Ac/L1/Voltage": 225.0,
        "/Ac/L2/Power": 20,
        "/Ac/L2/Current": 2.0,
        "/Ac/L2/Voltage": 226.0,
        "/Ac/L3/Power": 30,
        "/Ac/L3/Current": 3.0,
        "/Ac/L3/Voltage": 227.0,
    }


def test_unbekanntes_fehlt_statt_erfunden_zu_werden() -> None:
    drittel = Phase(1.26)
    stand = Netzstand(Quelle.SHELLY, 3.78, (drittel, drittel, drittel), None, False, False, None)
    werte = dbus_werte(stand)

    assert werte["/Source"] == "shelly"
    assert werte["/Sources/Ehz/Online"] == werte["/Sources/Shelly/Online"] == 0
    assert werte["/Ac/L2/Power"] == 1.3
    unbekannte = {pfad for pfad, wert in werte.items() if wert is None}
    assert unbekannte == {"/Ac/Energy/Forward", "/Ac/Energy/Reverse", "/Sources/Deviation"} | {
        f"/Ac/L{nummer}/{groesse}" for nummer in (1, 2, 3) for groesse in ("Current", "Voltage")
    }


def test_nachkommastellen() -> None:
    phase = Phase(1.26, 1.236, 225.26)
    werte = dbus_werte(Netzstand(Quelle.EHZ, 3.78, (phase, phase, phase), None, True, True, 1.6))
    assert werte["/Ac/Power"] == 3.8
    assert werte["/Ac/L3/Current"] == 1.24
    assert werte["/Ac/L3/Voltage"] == 225.3
    assert werte["/Sources/Deviation"] == 2
