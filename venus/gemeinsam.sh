# shellcheck shell=sh disable=SC2034
# Pfade und Schritte, die Einschalten und Ausschalten teilen. WURZEL ist nur in Tests gesetzt.

DIENSTNAME=venus-grid-meter
APP="$WURZEL/data/apps/$DIENSTNAME"
KONFIGURATION="$WURZEL/data/conf/$DIENSTNAME.ini"
DIENST="$WURZEL/service/$DIENSTNAME"
# Liegt im Arbeitsspeicher, damit die Dienstverwaltung nicht auf die SD-Karte schreibt.
DIENSTORDNER="$WURZEL/var/volatile/services/$DIENSTNAME"

ALTER_DIENST="$WURZEL/service/dbus-homeassistant"
ALTES_PROGRAMM="$WURZEL/data/dbus-homeassistant/dbus-mqtt.py"
ALTE_INSTALLATION="$WURZEL/data/dbus-homeassistant/install.sh"

RC_LOCAL="$WURZEL/data/rc.local"
ALTE_STARTZEILE="sh /data/dbus-homeassistant/install.sh"
STARTZEILE="sh /data/apps/$DIENSTNAME/venus/einschalten.sh > /var/log/$DIENSTNAME-start.log 2>&1 &"

# Nur einer der beiden Treiber darf beim Start von Venus laufen, sonst gäbe es zwei Netzzähler.
startzeile_ersetzen() {
    uebrige_zeilen=$(grep -vxF -e "$1" -e "$2" "$RC_LOCAL")
    printf '%s\n%s\n' "$uebrige_zeilen" "$2" > "$RC_LOCAL.neu"
    chmod 755 "$RC_LOCAL.neu"
    mv "$RC_LOCAL.neu" "$RC_LOCAL"
}

dienst_beenden() {
    [ -e "$DIENST" ] || return 0
    svc -dx "$DIENST" "$DIENST/log"
    rm "$DIENST"
    sleep 2
    rm -rf "$DIENSTORDNER"
}
