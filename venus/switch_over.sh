#!/bin/sh
# Switches to this driver, and back by itself if the utility meter does not lead or the Shelly is missing.
directory=$(dirname "$(realpath "$0")")
SECONDS_UNTIL_REVERSAL=${SECONDS_UNTIL_REVERSAL:-60}

reports() {
    path=$1
    expected_value=$2
    dbus -y com.victronenergy.grid.utility_meter "$path" GetValue 2>/dev/null | grep -qE "(^|= )'?$expected_value'?\$"
}

wait_for_both_sources() {
    for _ in $(seq "$SECONDS_UNTIL_REVERSAL"); do
        reports /Source '(utility_meter|combined)' && reports /Sources/Shelly/Online 1 && return 0
        sleep 1
    done
    return 1
}

sh "$directory/enable.sh" || exit 1
if wait_for_both_sources; then
    echo "Switched over, utility meter and Shelly deliver."
else
    echo "Not both sources deliver. Back to the old driver."
    sh "$directory/disable.sh"
    exit 1
fi
