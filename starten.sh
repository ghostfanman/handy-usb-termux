#!/bin/sh
# Startet die Handy-Steuerung
cd "$(dirname "$0")" && exec python3 handy_steuerung.py "$@"
