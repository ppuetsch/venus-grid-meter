#!/bin/sh
# Schaltet auf diesen Treiber um und von selbst zurück, wenn der Lesekopf nicht führt oder der Shelly fehlt.
ordner=$(dirname "$(realpath "$0")")
SEKUNDEN_BIS_ZUR_UMKEHR=${SEKUNDEN_BIS_ZUR_UMKEHR:-60}

meldet() {
    pfad=$1
    erwarteter_wert=$2
    dbus -y com.victronenergy.grid.ehz "$pfad" GetValue 2>/dev/null | grep -qE "(^|= )'?$erwarteter_wert'?\$"
}

auf_beide_quellen_warten() {
    for _ in $(seq "$SEKUNDEN_BIS_ZUR_UMKEHR"); do
        meldet /Source ehz && meldet /Sources/Shelly/Online 1 && return 0
        sleep 1
    done
    return 1
}

sh "$ordner/einschalten.sh" || exit 1
if auf_beide_quellen_warten; then
    echo "Umgeschaltet, Lesekopf und Shelly liefern."
else
    echo "Nicht beide Quellen liefern. Zurück zum abgelösten Treiber."
    sh "$ordner/ausschalten.sh"
    exit 1
fi
