#!/bin/sh
# The way back: stops this driver and starts the old one.
. "$(dirname "$(realpath "$0")")/common.sh"

replace_start_line "$START_LINE" "$OLD_START_LINE"
stop_service
[ -L "$OLD_SERVICE" ] || sh "$OLD_INSTALLER"
