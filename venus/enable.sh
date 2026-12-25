#!/bin/sh
# Replaces the old driver with this one. Also runs whenever Venus boots, and may run repeatedly.
# The old driver itself stays unchanged, disable.sh brings it back.
. "$(dirname "$(realpath "$0")")/common.sh"

stop_old_driver() {
    if [ -L "$OLD_SERVICE" ]; then
        svc -dx "$OLD_SERVICE"
        rm "$OLD_SERVICE"
    fi
    # Its start script only ends itself, the Python program would keep running.
    pkill -f "$OLD_PROGRAM"
}

start_service() {
    mkdir -p "$SERVICE_DIRECTORY"
    cp -R "$APP/venus/service/." "$SERVICE_DIRECTORY"
    chmod +x "$SERVICE_DIRECTORY/run" "$SERVICE_DIRECTORY/log/run"
    ln -s "$SERVICE_DIRECTORY" "$SERVICE"
}

if [ ! -f "$CONFIGURATION" ]; then
    echo "$CONFIGURATION is missing, the old driver stays in charge." >&2
    exit 1
fi
stop_service
stop_old_driver
start_service
replace_start_line "$OLD_START_LINE" "$START_LINE"
