#!/bin/sh
# Der Rückweg: beendet diesen Treiber und startet den abgelösten.
. "$(dirname "$(realpath "$0")")/gemeinsam.sh"

startzeile_ersetzen "$STARTZEILE" "$ALTE_STARTZEILE"
dienst_beenden
[ -L "$ALTER_DIENST" ] || sh "$ALTE_INSTALLATION"
