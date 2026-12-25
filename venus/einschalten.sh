#!/bin/sh
# Ersetzt den abgelösten Treiber durch diesen. Läuft auch bei jedem Start von Venus und darf mehrfach laufen.
# Am abgelösten Treiber ändert sich nichts, ausschalten.sh stellt ihn wieder her.
. "$(dirname "$(realpath "$0")")/gemeinsam.sh"

abgeloesten_treiber_beenden() {
    if [ -L "$ALTER_DIENST" ]; then
        svc -dx "$ALTER_DIENST"
        rm "$ALTER_DIENST"
    fi
    # Sein Startskript beendet nur sich selbst, das Python-Programm liefe weiter.
    pkill -f "$ALTES_PROGRAMM"
}

dienst_starten() {
    mkdir -p "$DIENSTORDNER"
    cp -R "$APP/venus/dienst/." "$DIENSTORDNER"
    chmod +x "$DIENSTORDNER/run" "$DIENSTORDNER/log/run"
    ln -s "$DIENSTORDNER" "$DIENST"
}

if [ ! -f "$KONFIGURATION" ]; then
    echo "$KONFIGURATION fehlt, es bleibt beim abgelösten Treiber." >&2
    exit 1
fi
dienst_beenden
abgeloesten_treiber_beenden
dienst_starten
startzeile_ersetzen "$ALTE_STARTZEILE" "$STARTZEILE"
