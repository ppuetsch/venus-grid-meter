# shellcheck shell=sh disable=SC2034
# Paths and steps shared by enable.sh and disable.sh. ROOT is only set in tests.

SERVICE_NAME=venus-grid-meter
APP="$ROOT/data/apps/$SERVICE_NAME"
CONFIGURATION="$ROOT/data/conf/$SERVICE_NAME.ini"
SERVICE="$ROOT/service/$SERVICE_NAME"
# Lives in memory, so that the service supervisor does not write to the SD card.
SERVICE_DIRECTORY="$ROOT/var/volatile/services/$SERVICE_NAME"

OLD_SERVICE="$ROOT/service/dbus-homeassistant"
OLD_PROGRAM="$ROOT/data/dbus-homeassistant/dbus-mqtt.py"
OLD_INSTALLER="$ROOT/data/dbus-homeassistant/install.sh"

RC_LOCAL="$ROOT/data/rc.local"
OLD_START_LINE="sh /data/dbus-homeassistant/install.sh"
START_LINE="sh /data/apps/$SERVICE_NAME/venus/enable.sh > /var/log/$SERVICE_NAME-start.log 2>&1 &"

# Only one of the two drivers may run when Venus boots, otherwise there would be two grid meters.
replace_start_line() {
    remaining_lines=$(grep -vxF -e "$1" -e "$2" "$RC_LOCAL")
    printf '%s\n%s\n' "$remaining_lines" "$2" > "$RC_LOCAL.new"
    chmod 755 "$RC_LOCAL.new"
    mv "$RC_LOCAL.new" "$RC_LOCAL"
}

stop_service() {
    [ -e "$SERVICE" ] || return 0
    svc -dx "$SERVICE" "$SERVICE/log"
    rm "$SERVICE"
    sleep 2
    rm -rf "$SERVICE_DIRECTORY"
}
