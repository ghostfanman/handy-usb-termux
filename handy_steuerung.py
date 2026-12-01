#!/usr/bin/env python3
"""Handy per USB steuern (ADB + SSH in Termux), dunkle Oberfläche.

Ablauf beim Verbinden:
  1. Warten, bis das Handy per USB mit freigegebenem USB-Debugging da ist.
  2. Bildschirm wecken, auf Entsperren warten.
  3. Port 8022 per ADB weiterleiten und SSH testen.
  4. Klappt SSH nicht: Termux starten (sshd startet per termux-services mit).
  5. Klappt es immer noch nicht: neue Termux-Sitzung öffnen und sshd eintippen,
     notfalls die komplette Ersteinrichtung (openssh, Schlüssel) eintippen.

Benötigt: Python 3 mit Tkinter, adb, ssh. Optional: scrcpy, Termux:API am Handy.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import platform
import queue
import re
import shlex
import shutil
import signal
import tarfile
import subprocess
import tempfile
import threading
import time
import urllib.request
import webbrowser
import tkinter as tk
from pathlib import Path
from urllib.parse import unquote, urlparse
from tkinter import filedialog, messagebox, scrolledtext, ttk
from tkinter import font as tkfont

APP_TITEL = "Handy-Steuerung (USB + Termux)"
SSH_PORT = 8022
TIKTOK_URL = "https://www.tiktok.com/@emanuelefan"
SSH_SCHLUESSEL = Path.home() / ".ssh" / "termux_ed25519"
TERMUX_PAKET = "com.termux"
TERMUX_API = "com.termux.api"
WIDGET_PAKET = "com.termux.widget"
# Laufzeit-Berechtigungen, die Termux:API für die Knöpfe braucht
API_RECHTE = [
    "android.permission.CAMERA",
    "android.permission.RECORD_AUDIO",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
    "android.permission.ACCESS_BACKGROUND_LOCATION",
    "android.permission.READ_SMS",
    "android.permission.SEND_SMS",
    "android.permission.READ_CALL_LOG",
    "android.permission.READ_CONTACTS",
    "android.permission.READ_PHONE_STATE",
]
# Bekannte Orte je Schnellzugriff, je nach Hersteller und App-Variante verschieden
SCHNELLZUGRIFF = {
    "Kamera": ["/sdcard/DCIM/Camera", "/sdcard/DCIM/100ANDRO", "/sdcard/DCIM"],
    "Screenshots": ["/sdcard/DCIM/Screenshots", "/sdcard/Pictures/Screenshots",
                    "/sdcard/Screenshots"],
    "Downloads": ["/sdcard/Download"],
    "Dokumente": ["/sdcard/Documents"],
    "WhatsApp-Medien": [
        "/sdcard/Android/media/com.whatsapp/WhatsApp/Media",
        "/sdcard/Android/media/com.whatsapp.w4b/WhatsApp Business/Media",
        "/sdcard/WhatsApp/Media",
        "/sdcard/WhatsApp Business/Media",
    ],
}
SCREENSHOT_ORDNER = Path.home() / "Bilder" / "Handy-Screenshots"
AUFNAHME_ORDNER = Path.home() / "Videos" / "Handy-Aufnahmen"
HANDY_ORDNER = Path.home() / "Bilder" / "Handy-Fotos"

# Farben des dunklen Designs
FARBE = {
    "bg": "#1e1f22",      # Fensterhintergrund
    "bg2": "#2b2d31",     # Felder, Listen
    "bg3": "#383a40",     # Knöpfe
    "bg4": "#4a4d55",     # Knopf aktiv
    "rand": "#45484f",
    "text": "#e6e6e6",
    "text2": "#a0a4ab",
    "akzent": "#4f8cff",
    "akzent2": "#6aa0ff",
    "gut": "#3fb950",
    "warn": "#d29922",
    "fehler": "#f85149",
}


# Erklärungen, die beim Überfahren mit der Maus erscheinen (Schlüssel = Knopftext)
TIPPS = {
    # Kopfbereich
    "Einrichtung": "Prüft PC und Handy Schritt für Schritt und zeigt genau, was noch fehlt "
                   "und wie es geht. Öffnet sich automatisch, wenn etwas nicht bereit ist.",
    "Jetzt prüfen": "Prüft alle Punkte sofort erneut (passiert sonst alle paar Sekunden).",
    "Schließen": "Schließt dieses Fenster.",
    "Befehl kopieren": "Kopiert den Befehl in die Zwischenablage des PCs.",
    "ADB neu starten": "Startet den ADB-Dienst auf dem PC neu. Hilft bei hängenden "
                       "Verbindungen.",
    "Termux automatisch installieren": "Lädt Termux von F-Droid und installiert es per USB "
                                       "auf dem Handy.",
    "Termux:API automatisch installieren": "Lädt Termux:API von F-Droid und installiert es "
                                           "per USB auf dem Handy.",
    "Automatisch einrichten": "Öffnet Termux, tippt die Einrichtung selbst ein und verbindet "
                              "per SSH. Das Handy muss entsperrt sein und Internet haben.",
    "Einrichtungsdatei aufs Handy legen": "Legt die Einrichtung als Skript in den "
                                          "Download-Ordner des Handys, falls das "
                                          "automatische Eintippen nicht klappt.",
    "Alle erteilen": "Erteilt Termux:API per ADB alle Berechtigungen. Fragt vorher nach.",
    "Einstellungsseite öffnen": "Öffnet am Handy die passende Einstellungsseite.",
    "Termux ausnehmen": "Nimmt Termux und Termux:API von der Akku-Optimierung aus.",
    "scrcpy automatisch installieren": "Lädt scrcpy von GitHub, prüft die Prüfsumme und "
                                       "installiert es ohne Passwort in ~/.local.",
    "Verbinden": "Stellt die Verbindung her: wartet auf das Handy, weckt es, wartet aufs "
                 "Entsperren, leitet Port 8022 weiter und startet bei Bedarf Termux und sshd. "
                 "Fehlt openssh, wird es in einer neuen Termux-Sitzung eingerichtet.",
    "Bildschirm bei USB anlassen": "Blau = an. Der Handybildschirm geht nicht aus, solange das "
                                   "USB-Kabel steckt. Gesperrte Handys nehmen keine Eingaben an.",
    # Start
    "Handy-Bildschirm anzeigen": "Öffnet den Handybildschirm in einem Fenster (scrcpy). Mit Maus "
                                 "und Tastatur bedienbar. Rechtsklick = Zurück, Mittelklick = Home.",
    "Screenshot": "Macht ein Bildschirmfoto des Handys, speichert es in ~/Bilder/Handy-Screenshots "
                  "und öffnet es.",
    "SSH-Terminal öffnen": "Öffnet ein Terminal am PC, das direkt in Termux auf dem Handy "
                           "angemeldet ist.",
    "Klingeln lassen": "Spielt etwa 6 Sekunden lang den eingestellten Klingelton ab. "
                       "Hilfreich, um das Handy zu finden.",
    "Vibrieren": "Lässt das Handy knapp eine Sekunde vibrieren.",
    "Taschenlampe an/aus": "Schaltet den Kamerablitz als Taschenlampe ein oder aus.",
    "Datei aufs Handy": "Wählt Dateien am PC aus und kopiert sie in den Download-Ordner des Handys.",
    "Kamera-Fotos holen": "Kopiert den kompletten Kamera-Ordner (DCIM/Camera) in einen Ordner "
                          "deiner Wahl am PC.",
    "Screenshots holen": "Kopiert alle Handy-Screenshots (DCIM/Screenshots) auf den PC.",
    "Benachrichtigung senden": "Zeigt einen eigenen Text als Benachrichtigung auf dem Handy an.",
    "Text vorlesen": "Das Handy liest den eingegebenen Text mit der Sprachausgabe laut vor.",
    "Text als Eingabe senden": "Tippt einen Text in das gerade aktive Eingabefeld auf dem Handy. "
                               "Umlaute gehen über die Zwischenablage.",
    "Termux öffnen": "Holt Termux auf dem Handy in den Vordergrund.",
    "Linux-Desktop starten": "Startet den grafischen Linux-Desktop (XFCE aus einer "
                             "proot-distro-Umgebung) in der App Termux:X11 auf dem Handy. "
                             "Läuft er schon, holt der Knopf ihn nach vorn. Darstellung "
                             "wie ein Monitor: Querformat, 1920x1080, Finger als Touchpad.",
    "Linux-Desktop beenden": "Beendet den Linux-Desktop und Termux:X11 auf dem Handy.",
    "Desktop-Symbol aufs Handy": "Richtet ein Symbol ein, das den Linux-Desktop direkt am "
                                 "Handy startet, ohne PC. Installiert dazu bei Bedarf "
                                 "Termux:Widget von F-Droid. Fragt vorher nach.",
    "Grenze aufheben": "Hebt die Android-Grenze für Hintergrundprozesse auf (Entwickleroption "
                       "„Einschränkungen für untergeordnete Prozesse deaktivieren“).",
    "Codex starten": "Startet den KI-Agenten Codex sichtbar in einer neuen Termux-Sitzung "
                     "auf dem Handy. Findet ihn direkt in Termux oder in einer "
                     "proot-distro-Umgebung (zum Beispiel Debian). Startet im Ordner "
                     "~/projekte, falls vorhanden.",
    "Neue Termux-Sitzung": "Öffnet in Termux eine weitere Sitzung, laufende Sitzungen "
                           "(zum Beispiel Codex) bleiben unberührt.",
    "Wakelock an": "Verhindert, dass Android Termux im Hintergrund schlafen legt. Kostet etwas Akku.",
    "Systeminfo anzeigen": "Zeigt Modell, Android-Version, Sicherheitspatch, Speicher, "
                           "Arbeitsspeicher, IP-Adressen und Akku in einem Fenster.",
    "Systeminfo": "Zeigt Modell, Android-Version, Sicherheitspatch, Speicher, Arbeitsspeicher, "
                  "IP-Adressen und Akku in einem Fenster.",
    "Akku-Details": "Ladestand, Zustand, Temperatur, Spannung und alle Rohwerte des Akkus.",
    "Speicherplatz": "Zeigt, wie viel Speicher auf dem Handy belegt und frei ist.",
    # Bildschirm
    "Anzeigen und steuern": "Handybildschirm im Fenster anzeigen und mit Maus und Tastatur bedienen.",
    "Handydisplay aus, am PC steuern": "Das Handydisplay bleibt dunkel (spart Akku), du bedienst "
                                       "das Handy trotzdem am PC.",
    "Nur ansehen (ohne Steuerung)": "Zeigt den Bildschirm nur an. Klicks im Fenster wirken nicht "
                                    "aufs Handy.",
    "Vollbild": "Zeigt den Handybildschirm im Vollbild. Beenden mit Alt+F.",
    "Immer im Vordergrund": "Das Handyfenster bleibt über allen anderen Fenstern.",
    "PC-Tastatur als echte Tastatur": "Meldet die PC-Tastatur dem Handy wie eine angeschlossene "
                                      "Hardware-Tastatur (besser für Spiele und Kürzel).",
    "Virtueller 2. Bildschirm (Desktop)": "Erzeugt einen zusätzlichen virtuellen Bildschirm in "
                                          "1920x1080. Apps lassen sich dort getrennt vom "
                                          "Handydisplay nutzen.",
    "Rückkamera als Webcam-Bild": "Zeigt das Live-Bild der Rückkamera am PC.",
    "Frontkamera als Webcam-Bild": "Zeigt das Live-Bild der Frontkamera am PC.",
    "Handy-Ton am PC hören": "Leitet den Ton des Handys auf die PC-Lautsprecher um. Fenster "
                             "schließen oder Strg+C im Terminal beendet es.",
    "Mikrofon des Handys am PC": "Gibt das Handy-Mikrofon über die PC-Lautsprecher aus.",
    "Screenshot-Ordner öffnen": "Öffnet ~/Bilder/Handy-Screenshots im Dateimanager.",
    "Aufnahme-Ordner öffnen": "Öffnet ~/Videos/Handy-Aufnahmen im Dateimanager.",
    "Bildschirmaufnahme starten": "Nimmt den Handybildschirm mit Ton als MP4 auf, ohne Fenster. "
                                  "Ein zweiter Klick beendet die Aufnahme.",
    "Aufnahme stoppen": "Beendet die laufende Bildschirmaufnahme und speichert das Video.",
    "Automatisch": "Schaltet die automatische Helligkeit wieder ein.",
    "Dunkelmodus an": "Schaltet das dunkle Design auf dem Handy ein.",
    "Dunkelmodus aus": "Schaltet das helle Design auf dem Handy ein.",
    "Auto-Drehen an": "Der Bildschirm dreht sich mit, wenn du das Handy drehst.",
    "Auto-Drehen aus": "Der Bildschirm bleibt in der aktuellen Ausrichtung.",
    "Display an/aus": "Drückt kurz die Einschalttaste: Display an oder aus.",
    "Werte vom Handy lesen": "Liest die aktuelle Helligkeit und das Bildschirm-Timeout vom Handy.",
    # Steuerung
    "Home": "Zum Startbildschirm.",
    "Zurück": "Zurück-Taste.",
    "Letzte Apps": "Zeigt die zuletzt benutzten Apps.",
    "Einschalttaste": "Drückt die Einschalttaste (Display an oder aus).",
    "Aufwecken": "Schaltet das Display ein, ohne es auszuschalten, falls es schon an ist.",
    "Schlafen": "Schaltet das Display aus.",
    "Lauter": "Lautstärke einen Schritt lauter.",
    "Leiser": "Lautstärke einen Schritt leiser.",
    "Stumm": "Ton stumm schalten oder wieder einschalten.",
    "Play/Pause": "Startet oder pausiert die Musik- oder Videowiedergabe.",
    "Vorheriger Titel": "Springt zum vorherigen Titel.",
    "Nächster Titel": "Springt zum nächsten Titel.",
    "Nach oben wischen": "Wischt von unten nach oben (zum Beispiel Entsperren ohne PIN oder "
                         "Liste nach unten blättern).",
    "Nach unten wischen": "Wischt von oben nach unten.",
    "Nach links wischen": "Wischt von rechts nach links (nächste Seite).",
    "Nach rechts wischen": "Wischt von links nach rechts (vorherige Seite).",
    "Benachrichtigungen": "Klappt die Benachrichtigungsleiste auf.",
    "Schnelleinstellungen": "Klappt die Schnelleinstellungen (WLAN, Bluetooth, ...) auf.",
    "Leisten schließen": "Schließt Benachrichtigungen und Schnelleinstellungen wieder.",
    "Text eingeben (auch Umlaute)": "Tippt einen Text ins aktive Eingabefeld auf dem Handy. "
                                    "Umlaute und mehrere Zeilen gehen über die Zwischenablage.",
    "Internetadresse öffnen": "Öffnet eine Adresse im Browser des Handys.",
    "Nummer wählen": "Öffnet die Telefon-App mit der Nummer. Der Anruf startet erst, wenn du am "
                     "Handy auf Anrufen tippst.",
    "Kamera-App": "Öffnet die Kamera-App des Handys.",
    "Einstellungen": "Öffnet die Einstellungen des Handys.",
    "Termux": "Holt Termux auf dem Handy in den Vordergrund.",
    # Apps
    "Systemapps zeigen": "Blau = auch vorinstallierte Systemapps auflisten.",
    "Neu laden": "Liest die Liste erneut vom Handy.",
    "Starten": "Startet die ausgewählte App auf dem Handy (auch per Doppelklick).",
    "Beenden": "Beendet die ausgewählte App sofort (Stopp erzwingen).",
    "App-Info am Handy": "Öffnet die App-Informationen (Berechtigungen, Speicher, ...) "
                         "auf dem Handy.",
    "APK sichern": "Kopiert die Installationsdatei(en) der App auf den PC.",
    "Cache/Daten löschen": "Löscht alle Daten der App. Anmeldungen und Einstellungen sind danach "
                           "weg. Fragt vorher nach.",
    "Deinstallieren": "Entfernt die ausgewählte App vom Handy. Fragt vorher nach.",
    "APK installieren ...": "Installiert eine oder mehrere APK-Dateien vom PC auf dem Handy.",
    # Dateien
    "Hoch": "Eine Ordnerebene nach oben (auch Rücktaste).",
    "Speicher": "Springt zum Hauptspeicher /sdcard.",
    "Auf PC kopieren ...": "Kopiert die ausgewählten Dateien und Ordner in einen Ordner am PC.",
    "Am PC öffnen": "Lädt die Datei kurz auf den PC und öffnet sie mit dem passenden Programm "
                    "(auch per Doppelklick).",
    "Dateien hierher senden ...": "Kopiert Dateien vom PC in den gerade angezeigten Handy-Ordner. "
                                  "Alternativ im Dateimanager kopieren und hier Strg+V drücken.",
    "Neuer Ordner": "Legt im angezeigten Ordner einen neuen Ordner an.",
    "Umbenennen": "Gibt dem ausgewählten Eintrag einen neuen Namen.",
    "Löschen": "Löscht die ausgewählten Dateien und Ordner endgültig. Fragt vorher nach.",
    "Kamera": "Springt zum Kamera-Ordner.",
    "Screenshots": "Springt zum Screenshot-Ordner.",
    "Downloads": "Springt zum Download-Ordner.",
    "Dokumente": "Springt zum Dokumente-Ordner.",
    "WhatsApp-Medien": "Springt zu den WhatsApp-Bildern, -Videos und -Sprachnachrichten "
                       "(normales WhatsApp oder WhatsApp Business).",
    # Termux
    "Ausführen": "Führt den Befehl in Termux aus und zeigt die Ausgabe darunter (auch Eingabetaste).",
    "Leeren": "Leert das Ausgabefeld.",
    "Foto (Rückkamera)": "Macht mit der Rückkamera ein Foto, holt es auf den PC und öffnet es.",
    "Foto (Frontkamera)": "Macht mit der Frontkamera ein Foto, holt es auf den PC und öffnet es.",
    "Mikrofon 10 s aufnehmen": "Nimmt 10 Sekunden über das Handy-Mikrofon auf und speichert die "
                               "Datei in ~/Videos/Handy-Aufnahmen.",
    "Standort": "Fragt den Standort des Handys ab und öffnet ihn auf Wunsch in OpenStreetMap.",
    "Zwischenablage lesen": "Zeigt, was auf dem Handy in der Zwischenablage liegt. Android "
                            "erlaubt das oft nur der App im Vordergrund. Zuverlässiger: "
                            "scrcpy öffnen, dann wird die Zwischenablage automatisch "
                            "mit dem PC abgeglichen.",
    "Zwischenablage setzen": "Legt einen Text in die Zwischenablage des Handys.",
    "Toast anzeigen": "Zeigt eine kurze Meldung unten auf dem Handybildschirm.",
    "Benachrichtigungen lesen": "Listet die aktuellen Benachrichtigungen des Handys. Braucht "
                                "den Benachrichtigungszugriff für Termux:API, fehlt er, "
                                "öffnet das Programm die Einstellungsseite am Handy.",
    "SMS lesen (20)": "Zeigt die letzten 20 SMS.",
    "SMS senden ...": "Schickt eine SMS über das Handy. Fragt vor dem Senden nach.",
    "Anrufliste (20)": "Zeigt die letzten 20 Anrufe.",
    "Kontakte": "Listet alle Kontakte des Handys.",
    "WLAN-Verbindung": "Zeigt Netzname, Signalstärke und IP der aktuellen WLAN-Verbindung.",
    "WLAN-Scan": "Listet die WLANs in der Umgebung.",
    "Sensoren auflisten": "Zeigt alle Sensoren des Handys.",
    "Lautstärken": "Zeigt die Lautstärken aller Tonkanäle.",
    "Wakelock aus": "Hebt den Termux-Wakelock wieder auf.",
    "Alle API-Berechtigungen erteilen": "Erteilt Termux:API per ADB alle Berechtigungen für "
                                        "Kamera, Mikrofon, Standort, SMS, Anrufliste und "
                                        "Kontakte. Fragt vorher nach.",
    "Pakete aktualisieren": "Aktualisiert alle Termux-Pakete (pkg upgrade). Kann einige Minuten "
                            "dauern.",
    # System
    "WLAN an": "Schaltet WLAN ein.",
    "WLAN aus": "Schaltet WLAN aus.",
    "Mobile Daten an": "Schaltet die mobilen Daten ein.",
    "Mobile Daten aus": "Schaltet die mobilen Daten aus.",
    "Bluetooth an": "Schaltet Bluetooth ein.",
    "Bluetooth aus": "Schaltet Bluetooth aus.",
    "Flugmodus an": "Schaltet den Flugmodus ein. Manche Android-Versionen erlauben das per ADB "
                    "nicht.",
    "Flugmodus aus": "Schaltet den Flugmodus aus.",
    "Nicht stören an": "Schaltet Nicht stören ein.",
    "Nicht stören aus": "Schaltet Nicht stören aus.",
    "Medien laut (15)": "Setzt die Medienlautstärke auf Stufe 15.",
    "Medien leise (3)": "Setzt die Medienlautstärke auf Stufe 3.",
    "Klingelton laut": "Setzt die Klingeltonlautstärke auf Stufe 15.",
    "Klingelton stumm": "Setzt die Klingeltonlautstärke auf 0.",
    "Prozesse": "Zeigt die 40 aktivsten Prozesse auf dem Handy.",
    "Netzwerk": "Zeigt die Netzwerkadressen und die WLAN-Verbindung.",
    "Logcat speichern ...": "Speichert die letzten 5000 Zeilen des Android-Systemprotokolls in "
                            "einer Textdatei (für Fehlersuche).",
    "Kabellos verbinden (WLAN-ADB)": "Schaltet ADB auf WLAN um. Danach kann das USB-Kabel ab, "
                                     "PC und Handy müssen im selben WLAN sein.",
    "WLAN-ADB trennen": "Beendet die kabellose ADB-Verbindung.",
    "Portweiterleitung erneuern": "Richtet die Weiterleitung von Port 8022 für SSH neu ein.",
    "Handy neu starten": "Startet das Handy neu. Fragt vorher nach.",
    "Handy ausschalten": "Schaltet das Handy aus. Fragt vorher nach.",
    # Steuerung, gezielt
    "Auf Koordinate tippen ...": "Tippt an einer bestimmten Bildschirmposition (x y in Pixeln).",
    "Lange drücken ...": "Drückt knapp eine Sekunde lang an einer Bildschirmposition.",
    "Bildschirm entsperren (ohne PIN)": "Weckt das Handy und wischt nach oben. Hilft nur ohne "
                                        "PIN, Muster oder Fingerabdruck.",
    # Apps, tiefer
    "App-Details": "Version, Installationsdatum, Ziel-Android, Quelle, App-Ops, Standby-Gruppe "
                   "und Speicherverbrauch der App.",
    "Berechtigungen ...": "Zeigt alle Laufzeit-Berechtigungen der App. Einzeln erteilen oder "
                          "entziehen, Doppelklick schaltet um.",
    "Deaktivieren": "Schaltet die App ab, ohne sie zu löschen. Sie verschwindet vom "
                    "Startbildschirm, bis du sie aktivierst. Fragt vorher nach.",
    "Aktivieren": "Schaltet eine deaktivierte App wieder ein.",
    "Für Nutzer entfernen": "Entfernt die App für deinen Nutzer, auch vorinstallierte Apps "
                            "(Debloat). Sie bleibt im System und lässt sich wiederherstellen.",
    "Wiederherstellen ...": "Holt eine für den Nutzer entfernte App zurück. Braucht den "
                            "Paketnamen.",
    "Akku-Optimierung aus": "Nimmt die App von der Akku-Optimierung aus, damit Android sie im "
                            "Hintergrund nicht anhält.",
    "Akku-Optimierung an": "Lässt Android die App wieder normal akku-optimieren.",
    "Hintergrund verbieten": "Die App darf nicht mehr im Hintergrund laufen. Spart Akku, "
                             "kann aber Benachrichtigungen verzögern.",
    "Hintergrund erlauben": "Hebt das Hintergrund-Verbot wieder auf.",
    # Erweitert
    "Animationen aus": "Schaltet alle Animationen ab. Das Handy wirkt deutlich schneller.",
    "Animationen schnell": "Animationen laufen doppelt so schnell (0,5x).",
    "Animationen normal": "Setzt die Animationen auf den Standard (1x).",
    "Schriftgröße ...": "Stellt die Schriftgröße des Handys als Faktor ein (1.0 = normal).",
    "Berührungen zeigen an": "Zeigt jede Berührung als Punkt. Gut für Bildschirmaufnahmen.",
    "Berührungen zeigen aus": "Blendet die Berührungspunkte wieder aus.",
    "Zeigerposition an": "Zeigt oben die genauen Koordinaten jeder Berührung (hilft bei "
                         "„Auf Koordinate tippen“).",
    "Zeigerposition aus": "Blendet die Koordinatenanzeige wieder aus.",
    "Auflösung/Dichte ändern ...": "Ändert Auflösung und Pixeldichte. Kleinere Dichte zeigt "
                                   "mehr Inhalt. Fragt vorher nach.",
    "Auflösung/Dichte zurücksetzen": "Stellt Auflösung und Dichte auf die Werkswerte zurück.",
    "Termux von Akku-Optimierung ausnehmen": "Verhindert, dass Android Termux und Termux:API "
                                             "im Hintergrund anhält. Macht SSH zuverlässiger.",
    "Ausnahmen anzeigen": "Listet alle Apps, die von der Akku-Optimierung ausgenommen sind.",
    "Tiefschlaf (Doze) erzwingen": "Versetzt das Handy sofort in den Tiefschlaf, um zu testen, "
                                   "wie Apps sich verhalten.",
    "Tiefschlaf beenden": "Beendet den erzwungenen Tiefschlaf und die Akku-Simulation.",
    "Wakelocks anzeigen": "Zeigt, welche Apps das Handy gerade wach halten.",
    "Temperaturen": "Zeigt die Temperatursensoren und den Hitzestatus.",
    "Akkustatistik zurücksetzen": "Löscht die Verbrauchsstatistik des Akkus. Fragt vorher nach.",
    "Privates DNS setzen ...": "Setzt einen DNS-über-TLS-Anbieter für das ganze Handy.",
    "Privates DNS automatisch": "Privates DNS auf automatisch (Standard).",
    "Privates DNS aus": "Schaltet privates DNS ab.",
    "Datensparmodus an": "Schränkt die Datennutzung von Apps im Hintergrund ein.",
    "Datensparmodus aus": "Schaltet den Datensparmodus aus.",
    "Gespeicherte WLANs": "Listet die gespeicherten WLAN-Netze.",
    "PC-Port am Handy freigeben ...": "Macht einen Dienst vom PC (zum Beispiel einen "
                                      "Testserver) am Handy unter localhost erreichbar.",
    "Weiterleitungen anzeigen": "Zeigt alle Portweiterleitungen zwischen PC und Handy.",
    "Einstellungs-Editor ...": "Alle versteckten Systemeinstellungen (system, secure, global) "
                               "ansehen, durchsuchen und ändern.",
    "Einstellungsseite öffnen ...": "Öffnet eine bestimmte Seite der Handy-Einstellungen "
                                    "direkt, auch versteckte.",
    "Aktivität starten ...": "Startet einen bestimmten Bildschirm einer App über seinen "
                             "Komponentennamen.",
    "Broadcast senden ...": "Sendet eine Systemnachricht (Intent-Broadcast). Für "
                            "Fortgeschrittene.",
    "Aktuelle App und Aktivität": "Zeigt, welche App und welcher Bildschirm gerade vorne ist.",
    "Größte Dateien im Speicher": "Sucht die 40 größten Dateien und Ordner im Handyspeicher. "
                                  "Kann etwas dauern.",
    "Arbeitsspeicher je App": "Zeigt, wie viel Arbeitsspeicher jede App belegt.",
    "Sensoren (System)": "Zeigt die Sensoren des Handys aus Sicht des Systems.",
    "Fehlerbericht erstellen ...": "Erstellt einen vollständigen Android-Fehlerbericht als ZIP. "
                                   "Dauert einige Minuten und enthält viele persönliche "
                                   "Daten, also nur gezielt weitergeben.",
    "Demo-Modus an": "Aufgeräumte Statusleiste (12:00 Uhr, voller Akku, keine Symbole) für "
                     "Screenshots.",
    "Demo-Modus aus": "Zeigt wieder die echte Statusleiste.",
    # ADB-Shell
    "Shell ausführen": "Führt den Befehl in der ADB-Shell des Handys aus (auch Eingabetaste).",
    "Ausgabe leeren": "Leert das Ausgabefeld der Shell.",
    "Logcat starten": "Zeigt die Systemmeldungen des Handys live an.",
    "Logcat stoppen": "Hält die Live-Ausgabe an.",
    "Logcat leeren": "Leert die Logcat-Anzeige.",
    "Logcat sichern ...": "Speichert die angezeigten Logcat-Zeilen in einer Textdatei.",
}


# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------

def finde_adb() -> str | None:
    return shutil.which("adb")


def finde_scrcpy() -> str | None:
    lokal = Path.home() / ".local" / "bin" / "scrcpy"
    if lokal.exists():
        return str(lokal)
    return shutil.which("scrcpy")


def ausfuehren(befehl: list[str], timeout: float = 30) -> tuple[int, str]:
    """Führt einen Befehl aus und liefert (Rückgabecode, Ausgabe)."""
    try:
        erg = subprocess.run(befehl, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        return 127, f"Programm nicht gefunden: {befehl[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"Zeitüberschreitung nach {timeout:.0f} s"
    text = (erg.stdout + erg.stderr).decode("utf-8", "replace").strip()
    return erg.returncode, text


def zeitstempel() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def json_schoen(text: str) -> str:
    """Formatiert JSON-Ausgaben von termux-api lesbar, sonst unverändert."""
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (ValueError, TypeError):
        return text


# --------------------------------------------------------------------------
# Zugriff auf das Handy
# --------------------------------------------------------------------------

class Handy:
    def __init__(self) -> None:
        self.adb = finde_adb() or "adb"
        self.serial: str | None = None

    # ---------- ADB ----------
    def adb_args(self) -> list[str]:
        return [self.adb] + (["-s", self.serial] if self.serial else [])

    def adb_cmd(self, *args: str, timeout: float = 30) -> tuple[int, str]:
        return ausfuehren(self.adb_args() + list(args), timeout=timeout)

    def shell(self, befehl: str, timeout: float = 30) -> tuple[int, str]:
        return self.adb_cmd("shell", befehl, timeout=timeout)

    def zustand(self) -> str:
        """'device', 'unauthorized', 'offline', 'kein Gerät' oder 'kein adb'."""
        rc, out = ausfuehren([self.adb, "devices"], timeout=10)
        if rc != 0:
            return "kein adb"
        geraete = [z.split("\t") for z in out.splitlines()[1:] if "\t" in z]
        if not geraete:
            self.serial = None
            return "kein Gerät"
        bereit = [s for s, st in geraete if st == "device"]
        if bereit:
            # USB bevorzugen, WLAN-Verbindungen haben einen Doppelpunkt
            usb = [s for s in bereit if ":" not in s]
            if self.serial not in bereit:
                self.serial = (usb or bereit)[0]
            return "device"
        self.serial = None
        return geraete[0][1]

    def ist_usb(self) -> bool:
        return bool(self.serial) and ":" not in self.serial

    def prop(self, name: str) -> str:
        return self.shell(f"getprop {name}", timeout=10)[1]

    def modell(self) -> str:
        return f"{self.prop('ro.product.model')} (Android {self.prop('ro.build.version.release')})"

    def akku_werte(self) -> dict[str, str]:
        _, out = self.shell("dumpsys battery", timeout=10)
        werte = {}
        for z in out.splitlines():
            if ":" in z:
                k, v = z.split(":", 1)
                werte[k.strip()] = v.strip()
        return werte

    def akku(self) -> str:
        w = self.akku_werte()
        laden = "lädt" if w.get("status") == "2" else "entlädt"
        if w.get("status") == "5":
            laden = "voll"
        temp = w.get("temperature", "")
        temp_txt = f", {int(temp) / 10:.1f} °C" if temp.isdigit() else ""
        return f"{w.get('level', '?')} % ({laden}{temp_txt})"

    def gesperrt(self) -> bool:
        _, out = self.shell("dumpsys window | grep isKeyguardShowing", timeout=10)
        return "isKeyguardShowing=true" in out

    def taste(self, code: str) -> None:
        self.shell(f"input keyevent {code}", timeout=10)

    def wecken(self) -> None:
        self.taste("KEYCODE_WAKEUP")

    def bildschirm_groesse(self) -> tuple[int, int]:
        _, out = self.shell("wm size", timeout=10)
        groesse = out.splitlines()[-1].split(":")[-1].strip() if out else "1080x2340"
        try:
            b, h = groesse.split("x")
            return int(b), int(h)
        except ValueError:
            return 1080, 2340

    def wischen(self, richtung: str) -> None:
        b, h = self.bildschirm_groesse()
        x, oben, unten = b // 2, int(h * 0.25), int(h * 0.75)
        links, rechts, y = int(b * 0.15), int(b * 0.85), h // 2
        wege = {"hoch": (x, unten, x, oben), "runter": (x, oben, x, unten),
                "links": (rechts, y, links, y), "rechts": (links, y, rechts, y)}
        x1, y1, x2, y2 = wege[richtung]
        self.shell(f"input swipe {x1} {y1} {x2} {y2} 250", timeout=10)

    def bildschirm_anlassen(self, an: bool) -> None:
        self.shell("svc power stayon " + ("usb" if an else "false"), timeout=10)

    def vordergrund_app(self) -> str:
        return self.shell("dumpsys activity activities 2>/dev/null | grep -m1 topResumedActivity",
                          timeout=10)[1]

    def app_starten(self, paket: str) -> tuple[int, str]:
        return self.shell(f"monkey -p {shlex.quote(paket)} "
                          "-c android.intent.category.LAUNCHER 1", timeout=15)

    def termux_starten(self) -> None:
        self.app_starten(TERMUX_PAKET)

    def termux_neue_sitzung(self) -> None:
        # Termux-Tastenkürzel Strg+Alt+C. Wischen vom Rand wäre die Zurück-Geste.
        self.shell("input keycombination KEYCODE_CTRL_LEFT KEYCODE_ALT_LEFT KEYCODE_C",
                   timeout=10)

    def tippen(self, text: str, enter: bool = True) -> None:
        """Tippt ASCII-Text in das aktive Eingabefeld (Leerzeichen werden zu %s)."""
        kodiert = text.replace(" ", "%s").replace("'", "'\\''")
        self.shell(f"input text '{kodiert}'", timeout=60)
        if enter:
            self.taste("KEYCODE_ENTER")

    def port_weiterleiten(self) -> tuple[int, str]:
        return self.adb_cmd("forward", f"tcp:{SSH_PORT}", f"tcp:{SSH_PORT}", timeout=10)

    def screenshot(self, ziel: Path) -> bool:
        try:
            daten = subprocess.run(self.adb_args() + ["exec-out", "screencap", "-p"],
                                   capture_output=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            return False
        if not daten.startswith(b"\x89PNG"):
            return False
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(daten)
        return True

    def ls(self, pfad: str) -> list[dict]:
        """Listet einen Ordner auf dem Handy (toybox ls -la)."""
        rc, out = self.shell(f"ls -laL {shlex.quote(pfad.rstrip('/') + '/')}", timeout=20)
        if rc != 0 and not out.strip().startswith(("total", "d", "-")):
            raise RuntimeError(out or "Ordner nicht lesbar")
        eintraege = []
        for zeile in out.splitlines():
            teile = zeile.split(None, 7)
            if len(teile) < 8 or zeile.startswith("total"):
                continue
            rechte, _, _, _, groesse, datum, uhrzeit, name = teile
            if " -> " in name:
                name = name.split(" -> ")[0]
            if name in (".", ".."):
                continue
            eintraege.append({
                "name": name,
                "ordner": rechte.startswith("d") or rechte.startswith("l"),
                "groesse": int(groesse) if groesse.isdigit() else 0,
                "datum": f"{datum} {uhrzeit}",
            })
        eintraege.sort(key=lambda e: (not e["ordner"], e["name"].lower()))
        return eintraege

    # ---------- SSH ----------
    def ssh_optionen(self) -> list[str]:
        """Gemeinsame Optionen für ssh und scp.

        Jedes Handy bekommt einen eigenen Eintrag in known_hosts. Sonst gilt der
        Hostschlüssel des ersten Handys für localhost:8022, und ssh lehnt jedes
        weitere Handy mit „Host key verification failed“ ab.
        """
        kennung = re.sub(r"[^A-Za-z0-9._-]", "_", self.serial or "handy")
        return ["-i", str(SSH_SCHLUESSEL), "-o", "IdentitiesOnly=yes",
                "-o", f"HostKeyAlias=termux-{kennung}",
                "-o", "StrictHostKeyChecking=accept-new"]

    def ssh_basis(self) -> list[str]:
        return (["ssh", "-p", str(SSH_PORT)] + self.ssh_optionen() +
                ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "localhost"])

    def ssh(self, befehl: str, timeout: float = 60) -> tuple[int, str]:
        return ausfuehren(self.ssh_basis() + [befehl], timeout=timeout)

    def ssh_bytes(self, befehl: str, timeout: float = 120) -> bytes:
        erg = subprocess.run(self.ssh_basis() + [befehl], capture_output=True,
                             timeout=timeout)
        return erg.stdout

    def ssh_ok(self) -> bool:
        if not SSH_SCHLUESSEL.exists():
            return False
        rc, out = self.ssh("echo SSH-OK", timeout=10)
        return rc == 0 and "SSH-OK" in out


# USB-Herstellerkennungen von Android-Handys (für den Hinweis "USB-Debugging aus")
ANDROID_HERSTELLER = {
    "04e8": "Samsung", "18d1": "Google", "2717": "Xiaomi", "12d1": "Huawei",
    "2a70": "OnePlus", "22b8": "Motorola", "0fce": "Sony", "1004": "LG",
    "22d9": "Oppo/Realme", "2d95": "Vivo", "2e04": "Nokia", "19d2": "ZTE",
    "2ae5": "Fairphone", "1bbb": "Alcatel/TCL", "0bb4": "HTC",
}
# Hersteller, die unter dieser Kennung fast nur Handys anbieten
NUR_HANDYS = {"18d1", "2717", "2a70", "22b8", "22d9", "2d95", "2e04", "2ae5"}
HANDY_WOERTER = re.compile(r"galaxy|android|mtp|phone|adb|pixel|nexus|redmi|xperia|moto",
                           re.IGNORECASE)


def usb_handy_vermutet() -> str | None:
    """Sucht per lsusb ein angestecktes Android-Handy, auch ohne USB-Debugging."""
    _, out = ausfuehren(["lsusb"], timeout=5)
    for zeile in out.splitlines():
        m = re.search(r"ID ([0-9a-f]{4}):[0-9a-f]{4}\s*(.*)", zeile)
        if not m or m.group(1) not in ANDROID_HERSTELLER:
            continue
        if m.group(1) in NUR_HANDYS or HANDY_WOERTER.search(m.group(2)):
            return ANDROID_HERSTELLER[m.group(1)]
    return None


def herunterladen(url: str, ziel: Path, melden=None) -> None:
    anfrage = urllib.request.Request(url, headers={"User-Agent": "handy-steuerung"})
    with urllib.request.urlopen(anfrage, timeout=60) as antwort, open(ziel, "wb") as datei:
        gesamt = int(antwort.headers.get("Content-Length") or 0)
        geladen, naechste = 0, 25
        while True:
            block = antwort.read(1 << 16)
            if not block:
                break
            datei.write(block)
            geladen += len(block)
            if melden and gesamt and geladen * 100 // gesamt >= naechste:
                melden(f"  {naechste} % von {groesse_text(gesamt)} geladen")
                naechste += 25


def json_laden(url: str) -> dict:
    anfrage = urllib.request.Request(url, headers={"User-Agent": "handy-steuerung"})
    with urllib.request.urlopen(anfrage, timeout=30) as antwort:
        return json.load(antwort)


def fdroid_apk_url(paket: str) -> str:
    """Download-Adresse der von F-Droid empfohlenen Version eines Pakets."""
    daten = json_laden(f"https://f-droid.org/api/v1/packages/{paket}")
    code = daten.get("suggestedVersionCode") or daten["packages"][0]["versionCode"]
    return f"https://f-droid.org/repo/{paket}_{code}.apk"


def einrichtungs_befehl(oeffentlich: str) -> str:
    """Befehl, der Termux für den Zugriff von diesem PC einrichtet."""
    return ("yes | pkg update && pkg install -y openssh termux-api termux-services && "
            "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
            f"echo {oeffentlich} >> ~/.ssh/authorized_keys && "
            "chmod 600 ~/.ssh/authorized_keys && sshd; sv-enable sshd")


DESKTOP_SKRIPT = r"""#!/data/data/com.termux/files/usr/bin/bash
# Von der Handy-Steuerung angelegt: startet den Linux-Desktop (XFCE) in Termux:X11
# Wie ein normaler Monitor: Querformat, 1920x1080, Finger steuert den Mauszeiger.
# Unten eine schmale Tastenleiste, die erste Taste blendet die Handytastatur ein.
# Klappt erst, wenn termux-x11 läuft, sonst wartet der Befehl. Daher mit Zeitgrenze.
ansicht() {
  timeout 10 termux-x11-preference forceOrientation:landscape \
    displayResolutionMode:exact displayResolutionExact:1920x1080 displayStretch:false \
    touchMode:Trackpad additionalKbdVisible:true adjustHeightForEK:true \
    "extra_keys_config:[['KEYBOARD','ESC','TAB','CTRL','ALT','LEFT','UP','DOWN','RIGHT']]" \
    >/dev/null 2>&1
}
if pgrep -f "handy-sitzun[g]|xfce4-sessio[n]" >/dev/null; then
  ansicht
  am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity >/dev/null 2>&1
  echo "Desktop läuft bereits."
  exit 0
fi
pkill -f "termux-x1[1] .*:0" 2>/dev/null
pulseaudio --start --exit-idle-time=-1 \
  --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1 auth-anonymous=1" 2>/dev/null
termux-x11 :0 -ac >/dev/null 2>&1 &
sleep 3
ansicht
am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity >/dev/null 2>&1
TZ_HANDY=$(getprop persist.sys.timezone)
# Mit Anmeldemaske (handy-sitzung), sonst direkt XFCE. Danach Termux:X11 schließen.
# Meldungen der Sitzung landen in ~/.desktop-sitzung.log (zur Fehlersuche).
nohup bash -c 'proot-distro login CONTAINER --shared-tmp -- bash -c \
  "export DISPLAY=:0 PULSE_SERVER=tcp:127.0.0.1 XDG_RUNTIME_DIR=/tmp TZ='"$TZ_HANDY"'; \
   [ -f /etc/default/locale ] && . /etc/default/locale && export LANG; \
   if [ -x /usr/local/bin/handy-sitzung ]; then exec /usr/local/bin/handy-sitzung; \
   else exec dbus-launch --exit-with-session startxfce4; fi"
  am broadcast -a com.termux.x11.ACTION_STOP -p com.termux.x11 >/dev/null 2>&1
  pkill -f "termux-x1[1] .*:0"' >~/.desktop-sitzung.log 2>&1 &
echo "Desktop startet in der App Termux:X11."
"""


def debug_schritte() -> list[str]:
    return [
        "Entwickleroptionen freischalten. Dazu die Einstellungen des Handys öffnen:",
        "  Samsung: „Telefoninfo“ → „Softwareinformationen“ → 7-mal auf „Buildnummer“ "
        "tippen.",
        "  Xiaomi, Redmi, POCO: „Über das Telefon“ → 7-mal auf „MIUI-Version“ bzw. "
        "„OS-Version“ tippen.",
        "  Google Pixel und die meisten anderen: „Über das Telefon“ → 7-mal auf "
        "„Build-Nummer“ tippen.",
        "  Danach die PIN eingeben. Die Meldung „Du bist jetzt Entwickler“ erscheint.",
        "In den Einstellungen „Entwickleroptionen“ öffnen (Samsung: ganz unten in der "
        "Liste, bei anderen meist unter „System“).",
        "„USB-Debugging“ einschalten und die Rückfrage bestätigen.",
        "Nur Xiaomi, Redmi, POCO: zusätzlich „USB-Debugging (Sicherheitseinstellungen)“ "
        "einschalten, sonst funktionieren Tippen und Wischen vom PC aus nicht.",
        "USB-Kabel ab- und wieder anstecken. Auf dem Handy erscheint „USB-Debugging "
        "zulassen?“: „Von diesem Computer immer zulassen“ ankreuzen und „Zulassen“ tippen.",
    ]


def schluessel_sicherstellen() -> str:
    """Legt bei Bedarf den SSH-Schlüssel an und gibt den öffentlichen Teil zurück."""
    if not SSH_SCHLUESSEL.exists():
        SSH_SCHLUESSEL.parent.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "pc-termux",
                        "-f", str(SSH_SCHLUESSEL), "-q"], check=True)
    return Path(str(SSH_SCHLUESSEL) + ".pub").read_text().strip()


def groesse_text(n: int) -> str:
    for einheit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {einheit}" if einheit == "B" else f"{n:.1f} {einheit}"
        n /= 1024
    return f"{n:.1f} TB"


# --------------------------------------------------------------------------
# Oberfläche
# --------------------------------------------------------------------------

class Tooltip:
    """Zeigt eine Erklärung, wenn die Maus kurz über einem Element ruht."""

    def __init__(self, app: tk.Tk) -> None:
        self.app = app
        self.fenster: tk.Toplevel | None = None
        self.job: str | None = None

    def anmelden(self, widget, quelle) -> None:
        widget.bind("<Enter>", lambda _e: self._planen(widget, quelle), add="+")
        widget.bind("<Leave>", lambda _e: self.weg(), add="+")
        widget.bind("<ButtonPress>", lambda _e: self.weg(), add="+")

    def _planen(self, widget, quelle) -> None:
        self.weg()
        self.job = self.app.after(600, lambda: self._zeigen(widget, quelle))

    def _zeigen(self, widget, quelle) -> None:
        self.job = None
        text = quelle() if callable(quelle) else quelle
        if not text or not widget.winfo_exists():
            return
        f = tk.Toplevel(self.app)
        f.wm_overrideredirect(True)
        try:
            f.wm_attributes("-type", "tooltip")
        except tk.TclError:
            pass
        tk.Label(f, text=text, justify="left", wraplength="9c", bg="#14161a",
                 fg=FARBE["text"], relief="solid", borderwidth=1, padx=9, pady=6,
                 highlightthickness=0).pack()
        f.update_idletasks()
        x = widget.winfo_rootx() + 14
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        breite, hoehe = f.winfo_reqwidth(), f.winfo_reqheight()
        if x + breite > widget.winfo_screenwidth():
            x = widget.winfo_screenwidth() - breite - 8
        if y + hoehe > widget.winfo_screenheight():
            y = widget.winfo_rooty() - hoehe - 6
        f.geometry(f"+{x}+{y}")
        self.fenster = f

    def weg(self) -> None:
        if self.job:
            self.app.after_cancel(self.job)
            self.job = None
        if self.fenster:
            self.fenster.destroy()
            self.fenster = None


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITEL)
        self.configure(bg=FARBE["bg"])

        self.handy = Handy()
        self.meldungen: queue.Queue = queue.Queue()
        self.verbinden_sperre = threading.Lock()
        self.ssh_bereit = False
        self.lampe_an = False
        self.aufnahme: subprocess.Popen | None = None
        self.datei_pfad = "/sdcard"

        self.var_geraet = tk.StringVar(value="wird geprüft ...")
        self.var_akku = tk.StringVar(value="-")
        self.var_ssh = tk.StringVar(value="-")
        self.var_anlassen = tk.BooleanVar(value=True)
        self.anlassen = True          # Kopie für Hintergrund-Threads
        self.assistent: tk.Toplevel | None = None
        self.e_laeuft = False
        self.e_daten: list[dict] = []
        self.e_fest = False
        self.auto_versucht: str | None = None
        self.logcat_proz: subprocess.Popen | None = None
        self.logfilter = ""
        self.shell_verlauf: list[str] = []
        self.shell_pos = 0

        self._design()
        self._oberflaeche()
        self.tooltip = Tooltip(self)
        self._tipps_anmelden(self)
        self._zwischenablage_einrichten()

        # Größe aus dem Inhalt berechnen (wichtig bei 4K und Skalierung)
        self.update_idletasks()
        breite, hoehe = self.winfo_reqwidth(), self.winfo_reqheight()
        self.minsize(breite, hoehe)
        self.geometry(f"{breite}x{int(hoehe * 1.15)}")

        self.after(100, self._queue_abarbeiten)
        self.after(300, lambda: threading.Thread(target=self._status_schleife,
                                                 daemon=True).start())
        self.protocol("WM_DELETE_WINDOW", self._beenden)


    # ======================================================================
    # Design
    # ======================================================================
    def _design(self) -> None:
        f = FARBE
        # Klassische Tk-Widgets und Tk-Dialoge (Datei- und Meldungsfenster)
        for muster, wert in [
            ("*Background", f["bg"]), ("*Foreground", f["text"]),
            ("*activeBackground", f["bg4"]), ("*activeForeground", f["text"]),
            ("*selectBackground", f["akzent"]), ("*selectForeground", "#ffffff"),
            ("*highlightBackground", f["bg"]), ("*highlightColor", f["akzent"]),
            ("*insertBackground", f["text"]), ("*troughColor", f["bg2"]),
            ("*Entry.Background", f["bg2"]), ("*Listbox.Background", f["bg2"]),
            ("*Text.Background", f["bg2"]), ("*disabledForeground", f["text2"]),
            ("*TCombobox*Listbox.background", f["bg2"]),
            ("*TCombobox*Listbox.foreground", f["text"]),
            ("*TCombobox*Listbox.selectBackground", f["akzent"]),
        ]:
            self.option_add(muster, wert)

        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=f["bg"], foreground=f["text"],
                    fieldbackground=f["bg2"], bordercolor=f["rand"],
                    lightcolor=f["bg3"], darkcolor=f["bg"], troughcolor=f["bg2"],
                    focuscolor=f["akzent"], selectbackground=f["akzent"],
                    selectforeground="#ffffff", insertcolor=f["text"],
                    arrowcolor=f["text"])
        s.map(".", foreground=[("disabled", f["text2"])])
        s.configure("TFrame", background=f["bg"])
        s.configure("Karte.TFrame", background=f["bg2"])
        s.configure("TLabel", background=f["bg"], foreground=f["text"])
        s.configure("Karte.TLabel", background=f["bg2"])
        s.configure("Leise.TLabel", foreground=f["text2"])
        s.configure("Gut.TLabel", foreground=f["gut"])
        s.configure("Warn.TLabel", foreground=f["warn"])
        s.configure("Fehler.TLabel", foreground=f["fehler"])
        s.configure("Titel.TLabel", font=("TkDefaultFont", 11, "bold"))
        s.configure("Link.TLabel", foreground=f["akzent2"],
                    font=("TkDefaultFont", 10, "underline"))
        s.configure("LinkAktiv.TLabel", foreground="#ffffff",
                    font=("TkDefaultFont", 10, "underline"))
        s.configure("TLabelframe", background=f["bg"], bordercolor=f["rand"],
                    relief="solid", borderwidth=1)
        s.configure("TLabelframe.Label", background=f["bg"], foreground=f["akzent2"])
        s.configure("TButton", background=f["bg3"], foreground=f["text"],
                    bordercolor=f["rand"], lightcolor=f["bg3"], darkcolor=f["bg3"],
                    padding=(10, 5), focusthickness=0)
        s.map("TButton",
              background=[("pressed", f["akzent"]), ("active", f["bg4"])],
              lightcolor=[("active", f["bg4"])], darkcolor=[("active", f["bg4"])])
        s.configure("Akzent.TButton", background=f["akzent"], foreground="#ffffff",
                    lightcolor=f["akzent"], darkcolor=f["akzent"],
                    font=("TkDefaultFont", 10, "bold"), padding=(16, 8))
        s.map("Akzent.TButton",
              background=[("pressed", f["akzent"]), ("active", f["akzent2"])],
              lightcolor=[("active", f["akzent2"])], darkcolor=[("active", f["akzent2"])])
        s.configure("Gefahr.TButton", foreground=f["fehler"])
        s.configure("TCheckbutton", background=f["bg"], foreground=f["text"],
                    indicatorbackground=f["bg2"], indicatorforeground=f["akzent2"])
        s.map("TCheckbutton", background=[("active", f["bg"])],
              indicatorbackground=[("selected", f["bg2"])])
        s.configure("TEntry", fieldbackground=f["bg2"], foreground=f["text"],
                    bordercolor=f["rand"], lightcolor=f["bg2"], darkcolor=f["bg2"],
                    padding=5)
        s.map("TEntry", bordercolor=[("focus", f["akzent"])])
        s.configure("TCombobox", fieldbackground=f["bg2"], background=f["bg3"],
                    foreground=f["text"], arrowcolor=f["text"], padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", f["bg2"])],
              foreground=[("readonly", f["text"])],
              selectbackground=[("readonly", f["bg2"])])
        s.configure("TNotebook", background=f["bg"], bordercolor=f["rand"],
                    tabmargins=(6, 6, 6, 0))
        s.configure("TNotebook.Tab", background=f["bg2"], foreground=f["text2"],
                    padding=(14, 6), bordercolor=f["rand"], lightcolor=f["bg2"])
        s.map("TNotebook.Tab",
              background=[("selected", f["bg3"]), ("active", f["bg3"])],
              foreground=[("selected", f["text"])],
              lightcolor=[("selected", f["akzent"])])
        s.configure("Treeview", background=f["bg2"], fieldbackground=f["bg2"],
                    foreground=f["text"], bordercolor=f["rand"],
                    rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + 10)
        s.map("Treeview", background=[("selected", f["akzent"])],
              foreground=[("selected", "#ffffff")])
        s.configure("Treeview.Heading", background=f["bg3"], foreground=f["text"],
                    bordercolor=f["rand"], relief="flat")
        s.map("Treeview.Heading", background=[("active", f["bg4"])])
        s.configure("Vertical.TScrollbar", background=f["bg3"], troughcolor=f["bg2"],
                    bordercolor=f["bg2"], arrowcolor=f["text2"])
        s.map("Vertical.TScrollbar", background=[("active", f["bg4"])])
        s.configure("Horizontal.TScale", background=f["akzent"], troughcolor=f["bg2"])

    def _haekchen(self, eltern, text: str, variable, command=None) -> tk.Checkbutton:
        """Gut sichtbares Häkchenfeld (ttk zeichnet es bei 4K winzig)."""
        return tk.Checkbutton(
            eltern, text=text, variable=variable, command=command,
            indicatoron=False, bg=FARBE["bg3"], fg=FARBE["text"],
            selectcolor=FARBE["akzent"], activebackground=FARBE["bg4"],
            activeforeground=FARBE["text"], highlightthickness=0, borderwidth=0,
            relief="flat", offrelief="flat", padx=10, pady=4)

    def _textfeld(self, eltern, hoehe: int = 10) -> scrolledtext.ScrolledText:
        feld = scrolledtext.ScrolledText(
            eltern, height=hoehe, wrap="word", font=("DejaVu Sans Mono", 10),
            bg=FARBE["bg2"], fg=FARBE["text"], insertbackground=FARBE["text"],
            relief="flat", borderwidth=0, highlightthickness=1,
            highlightbackground=FARBE["rand"], highlightcolor=FARBE["akzent"])
        feld.vbar.configure(bg=FARBE["bg3"], troughcolor=FARBE["bg2"],
                            activebackground=FARBE["bg4"], relief="flat",
                            borderwidth=0, highlightthickness=0)
        return feld

    # ======================================================================
    # Aufbau
    # ======================================================================
    def _oberflaeche(self) -> None:
        kopf = ttk.Frame(self, padding=(12, 10, 12, 4))
        kopf.pack(fill="x")
        status = ttk.Frame(kopf)
        status.pack(side="left", fill="x", expand=True)
        self.lbl_status = {}
        for zeile, (name, var) in enumerate([("Handy", self.var_geraet),
                                             ("Akku", self.var_akku),
                                             ("SSH/Termux", self.var_ssh)]):
            ttk.Label(status, text=name, style="Leise.TLabel", width=11).grid(
                row=zeile, column=0, sticky="w")
            lbl = ttk.Label(status, textvariable=var, width=48)
            lbl.grid(row=zeile, column=1, sticky="w")
            self.lbl_status[name] = lbl
            lbl.bind("<Button-3>", self._status_menue)
            lbl._tipp = "Rechtsklick: Status in die Zwischenablage kopieren."

        rechts = ttk.Frame(kopf)
        rechts.pack(side="right")
        knopfzeile = ttk.Frame(rechts)
        knopfzeile.pack(anchor="e")
        ttk.Button(knopfzeile, text="Einrichtung",
                   command=self.einrichtung_oeffnen).pack(side="left", padx=(0, 6))
        ttk.Button(knopfzeile, text="Verbinden", style="Akzent.TButton",
                   command=self.verbinden).pack(side="left")
        self._haekchen(rechts, "Bildschirm bei USB anlassen", self.var_anlassen,
                       self._anlassen_umschalten).pack(anchor="e", pady=(6, 0))
        tiktok = ttk.Label(rechts, text="Folge mir auf TikTok: @emanuelefan",
                           style="Link.TLabel", cursor="hand2")
        tiktok.pack(anchor="e", pady=(6, 0))
        tiktok.bind("<Button-1>", lambda _e: webbrowser.open(TIKTOK_URL))
        tiktok.bind("<Enter>", lambda _e: tiktok.configure(style="LinkAktiv.TLabel"), add="+")
        tiktok.bind("<Leave>", lambda _e: tiktok.configure(style="Link.TLabel"), add="+")
        tiktok._tipp = "Öffnet den TikTok-Kanal @emanuelefan im Browser."

        self.reiter = ttk.Notebook(self)
        self.reiter.pack(fill="both", expand=True, padx=10, pady=4)
        for titel, aufbau in [("Start", self._reiter_start),
                              ("Bildschirm", self._reiter_bildschirm),
                              ("Steuerung", self._reiter_steuerung),
                              ("Apps", self._reiter_apps),
                              ("Dateien", self._reiter_dateien),
                              ("Termux", self._reiter_termux),
                              ("System", self._reiter_system),
                              ("Erweitert", self._reiter_erweitert),
                              ("ADB-Shell", self._reiter_shell)]:
            seite = ttk.Frame(self.reiter, padding=10)
            self.reiter.add(seite, text=titel)
            aufbau(seite)

        unten = ttk.LabelFrame(self, text="Protokoll", padding=6)
        unten.pack(fill="both", padx=10, pady=(4, 10))
        self.log = self._textfeld(unten, hoehe=7)
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("fehler", foreground=FARBE["fehler"])
        self.log.tag_configure("gut", foreground=FARBE["gut"])
        self.log.tag_configure("zeit", foreground=FARBE["text2"])
        self.log.configure(state="disabled")
        # Auch im schreibgeschützten Protokoll markieren und kopieren können
        self.log.bind("<1>", lambda _e: self.log.focus_set(), add="+")
        self.log._tipp = "Protokoll aller Aktionen. Markieren und Strg+C kopiert, Rechtsklick öffnet ein Menü."


    def _knopfgruppe(self, eltern, titel: str, eintraege, spalten: int = 1,
                     zeile: int = 0, spalte: int = 0, breite: int = 1):
        rahmen = ttk.LabelFrame(eltern, text=titel, padding=8)
        rahmen.grid(row=zeile, column=spalte, columnspan=breite, sticky="nsew",
                    padx=4, pady=4)
        for i, eintrag in enumerate(eintraege):
            text, befehl = eintrag[0], eintrag[1]
            stil = eintrag[2] if len(eintrag) > 2 else "TButton"
            ttk.Button(rahmen, text=text, command=befehl, style=stil).grid(
                row=i // spalten, column=i % spalten, sticky="ew", padx=2, pady=2)
        for c in range(spalten):
            rahmen.columnconfigure(c, weight=1)
        return rahmen

    # ---------- Reiter: Start ----------
    def _reiter_start(self, s) -> None:
        for c in range(3):
            s.columnconfigure(c, weight=1, uniform="start")
        self._knopfgruppe(s, "Bildschirm", [
            ("Handy-Bildschirm anzeigen", lambda: self.scrcpy()),
            ("Screenshot", self.screenshot),
            ("SSH-Terminal öffnen", self.terminal_oeffnen),
        ], zeile=0, spalte=0)
        self._knopfgruppe(s, "Schnellaktionen", [
            ("Klingeln lassen", self.klingeln),
            ("Vibrieren", lambda: self._ssh_aktion("termux-vibrate -d 800", "Vibriert.")),
            ("Taschenlampe an/aus", self.lampe),
        ], zeile=0, spalte=1)
        self._knopfgruppe(s, "Dateien", [
            ("Datei aufs Handy", lambda: self.dateien_senden("/sdcard/Download")),
            ("Kamera-Fotos holen", lambda: self._ordner_holen_dialog("Kamera")),
            ("Screenshots holen",
             lambda: self._ordner_holen_dialog("Screenshots")),
        ], zeile=0, spalte=2)
        self._knopfgruppe(s, "Mitteilen", [
            ("Benachrichtigung senden", self.benachrichtigung),
            ("Text vorlesen", self.vorlesen),
            ("Text als Eingabe senden", self.text_senden),
        ], zeile=1, spalte=0)
        self._knopfgruppe(s, "Termux", [
            ("Termux öffnen", lambda: self._hg(self.handy.termux_starten,
                                               "Termux gestartet.")),
            ("Neue Termux-Sitzung", self.neue_sitzung),
            ("Codex starten", self.codex_starten),
            ("Linux-Desktop starten", self.desktop_starten),
            ("Linux-Desktop beenden", self.desktop_beenden),
            ("Desktop-Symbol aufs Handy", self.desktop_symbol),
            ("Wakelock an", lambda: self._ssh_aktion("termux-wake-lock",
                                                     "Termux bleibt wach.")),
        ], zeile=1, spalte=1)
        self._knopfgruppe(s, "Info", [
            ("Systeminfo anzeigen", self.systeminfo),
            ("Akku-Details", self.akku_details),
            ("Speicherplatz", lambda: self._adb_anzeigen(
                "Speicherplatz", "df -h /data /sdcard 2>/dev/null")),
        ], zeile=1, spalte=2)

    # ---------- Reiter: Bildschirm ----------
    def _reiter_bildschirm(self, s) -> None:
        for c in range(3):
            s.columnconfigure(c, weight=1, uniform="bs")
        self._knopfgruppe(s, "Spiegeln (scrcpy)", [
            ("Anzeigen und steuern", lambda: self.scrcpy()),
            ("Handydisplay aus, am PC steuern",
             lambda: self.scrcpy(["--turn-screen-off"])),
            ("Nur ansehen (ohne Steuerung)", lambda: self.scrcpy(["--no-control"])),
            ("Vollbild", lambda: self.scrcpy(["--fullscreen"])),
            ("Immer im Vordergrund", lambda: self.scrcpy(["--always-on-top"])),
            ("PC-Tastatur als echte Tastatur",
             lambda: self.scrcpy(["--keyboard=uhid"])),
        ], zeile=0, spalte=0)
        self._knopfgruppe(s, "Extras (scrcpy)", [
            ("Virtueller 2. Bildschirm (Desktop)",
             lambda: self.scrcpy(["--new-display=1920x1080/160"])),
            ("Rückkamera als Webcam-Bild",
             lambda: self.scrcpy(["--video-source=camera", "--camera-facing=back",
                                  "--no-audio"])),
            ("Frontkamera als Webcam-Bild",
             lambda: self.scrcpy(["--video-source=camera", "--camera-facing=front",
                                  "--no-audio"])),
            ("Handy-Ton am PC hören", lambda: self.scrcpy(["--no-video",
                                                            "--no-control"])),
            ("Mikrofon des Handys am PC",
             lambda: self.scrcpy(["--no-video", "--no-control",
                                  "--audio-source=mic"])),
        ], zeile=0, spalte=1)
        aufn = self._knopfgruppe(s, "Aufnahme", [
            ("Screenshot", self.screenshot),
            ("Screenshot-Ordner öffnen", lambda: self._oeffnen(SCREENSHOT_ORDNER)),
            ("Aufnahme-Ordner öffnen", lambda: self._oeffnen(AUFNAHME_ORDNER)),
        ], zeile=0, spalte=2)
        self.knopf_aufnahme = ttk.Button(aufn, text="Bildschirmaufnahme starten",
                                         command=self.aufnahme_umschalten)
        self.knopf_aufnahme.grid(row=3, column=0, sticky="ew", padx=2, pady=2)

        einst = ttk.LabelFrame(s, text="Anzeige-Einstellungen", padding=10)
        einst.grid(row=1, column=0, columnspan=3, sticky="nsew", padx=4, pady=4)
        einst.columnconfigure(1, weight=1)
        ttk.Label(einst, text="Helligkeit").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.var_hell = tk.IntVar(value=128)
        regler = tk.Scale(einst, from_=1, to=255, variable=self.var_hell,
                          orient="horizontal", showvalue=True, bg=FARBE["bg3"],
                          fg=FARBE["text"], troughcolor=FARBE["bg2"],
                          activebackground=FARBE["akzent2"], highlightthickness=0,
                          borderwidth=0, sliderrelief="flat", width=16)
        regler.grid(row=0, column=1, sticky="ew")
        regler.bind("<ButtonRelease-1>", lambda _e: self.helligkeit_setzen())
        regler._tipp = ("Helligkeit von 1 bis 255. Beim Loslassen wird sie gesetzt, die "
                        "automatische Helligkeit geht dabei aus.")
        ttk.Button(einst, text="Automatisch", command=lambda: self._adb_aktion(
            "settings put system screen_brightness_mode 1",
            "Automatische Helligkeit an.")).grid(row=0, column=2, padx=6)

        ttk.Label(einst, text="Bildschirm aus nach").grid(row=1, column=0, sticky="w",
                                                          pady=8)
        self.var_timeout = tk.StringVar(value="1 min")
        cb = ttk.Combobox(einst, textvariable=self.var_timeout, state="readonly",
                          width=12, values=["15 s", "30 s", "1 min", "2 min", "5 min",
                                            "10 min", "30 min"])
        cb.grid(row=1, column=1, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.timeout_setzen())
        cb._tipp = "Nach dieser Zeit ohne Bedienung geht das Handydisplay aus."


        zeile = ttk.Frame(einst)
        zeile.grid(row=2, column=0, columnspan=3, sticky="w")
        for text, befehl, ok in [
            ("Dunkelmodus an", "cmd uimode night yes", "Dunkelmodus an."),
            ("Dunkelmodus aus", "cmd uimode night no", "Dunkelmodus aus."),
            ("Auto-Drehen an", "settings put system accelerometer_rotation 1",
             "Automatisches Drehen an."),
            ("Auto-Drehen aus", "settings put system accelerometer_rotation 0",
             "Automatisches Drehen aus."),
            ("Display an/aus", "input keyevent KEYCODE_POWER", None),
        ]:
            ttk.Button(zeile, text=text,
                       command=lambda b=befehl, o=ok: self._adb_aktion(b, o)).pack(
                side="left", padx=(0, 6))
        ttk.Button(zeile, text="Werte vom Handy lesen",
                   command=self.anzeige_lesen).pack(side="left", padx=(12, 0))

    # ---------- Reiter: Steuerung ----------
    def _reiter_steuerung(self, s) -> None:
        for c in range(3):
            s.columnconfigure(c, weight=1, uniform="st")
        t = lambda code: (lambda: self._hg(lambda: self.handy.taste(code)))
        self._knopfgruppe(s, "Navigation", [
            ("Home", t("KEYCODE_HOME")), ("Zurück", t("KEYCODE_BACK")),
            ("Letzte Apps", t("KEYCODE_APP_SWITCH")), ("Einschalttaste", t("KEYCODE_POWER")),
            ("Aufwecken", t("KEYCODE_WAKEUP")), ("Schlafen", t("KEYCODE_SLEEP")),
        ], spalten=2, zeile=0, spalte=0)
        self._knopfgruppe(s, "Medien und Lautstärke", [
            ("Lauter", t("KEYCODE_VOLUME_UP")), ("Leiser", t("KEYCODE_VOLUME_DOWN")),
            ("Stumm", t("KEYCODE_VOLUME_MUTE")), ("Play/Pause", t("KEYCODE_MEDIA_PLAY_PAUSE")),
            ("Vorheriger Titel", t("KEYCODE_MEDIA_PREVIOUS")),
            ("Nächster Titel", t("KEYCODE_MEDIA_NEXT")),
        ], spalten=2, zeile=0, spalte=1)
        w = lambda r: (lambda: self._hg(lambda: self.handy.wischen(r)))
        self._knopfgruppe(s, "Wischen und Leisten", [
            ("Nach oben wischen", w("hoch")), ("Nach unten wischen", w("runter")),
            ("Nach links wischen", w("links")), ("Nach rechts wischen", w("rechts")),
            ("Benachrichtigungen", lambda: self._adb_aktion(
                "cmd statusbar expand-notifications")),
            ("Schnelleinstellungen", lambda: self._adb_aktion(
                "cmd statusbar expand-settings")),
            ("Leisten schließen", lambda: self._adb_aktion("cmd statusbar collapse")),
        ], spalten=2, zeile=0, spalte=2)
        self._knopfgruppe(s, "Öffnen", [
            ("Text eingeben (auch Umlaute)", self.text_senden),
            ("Internetadresse öffnen", self.url_oeffnen),
            ("Nummer wählen", self.nummer_waehlen),
            ("Kamera-App", lambda: self._adb_aktion(
                "am start -a android.media.action.STILL_IMAGE_CAMERA")),
            ("Einstellungen", lambda: self._adb_aktion(
                "am start -a android.settings.SETTINGS")),
            ("Termux", lambda: self._hg(self.handy.termux_starten)),
            ("Auf Koordinate tippen ...", lambda: self.koordinate(lang=False)),
            ("Lange drücken ...", lambda: self.koordinate(lang=True)),
            ("Bildschirm entsperren (ohne PIN)", self.entsperren),
        ], spalten=3, zeile=1, spalte=0, breite=3)

    # ---------- Reiter: Apps ----------
    def _reiter_apps(self, s) -> None:
        s.columnconfigure(0, weight=1)
        s.rowconfigure(1, weight=1)
        leiste = ttk.Frame(s)
        leiste.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(leiste, text="Suche").pack(side="left")
        self.var_app_filter = tk.StringVar()
        feld = ttk.Entry(leiste, textvariable=self.var_app_filter, width=30)
        feld.pack(side="left", padx=6)
        self.var_app_filter.trace_add("write", lambda *_: self._apps_filtern())
        feld._tipp = "Filtert die Liste während des Tippens nach Paketnamen."

        self.var_systemapps = tk.BooleanVar(value=False)
        self._haekchen(leiste, "Systemapps zeigen", self.var_systemapps,
                       self.apps_laden).pack(side="left", padx=10)
        ttk.Button(leiste, text="Neu laden", command=self.apps_laden).pack(side="left")
        self.lbl_apps = ttk.Label(leiste, text="", style="Leise.TLabel")
        self.lbl_apps.pack(side="left", padx=10)

        rahmen = ttk.Frame(s)
        rahmen.grid(row=1, column=0, sticky="nsew")
        rahmen.columnconfigure(0, weight=1)
        rahmen.rowconfigure(0, weight=1)
        self.app_liste = ttk.Treeview(rahmen, columns=("paket", "status"),
                                      show="headings", height=10, selectmode="browse")
        self.app_liste.heading("paket", text="Paketname")
        self.app_liste.heading("status", text="Status")
        self.app_liste.column("paket", width=420)
        self.app_liste.column("status", width=150)
        self.app_liste.tag_configure("aus", foreground=FARBE["warn"])
        self.app_status: dict[str, str] = {}
        self.app_liste.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(rahmen, orient="vertical", command=self.app_liste.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.app_liste.configure(yscrollcommand=sb.set)
        self.app_liste.bind("<Double-1>", lambda _e: self._app_aktion("starten"))
        self.app_liste.bind("<Control-c>", lambda _e: self._baum_kopieren(self.app_liste))
        self.app_liste.bind("<Button-3>", lambda e: self._baum_menue(e, self.app_liste, [
            ("Starten", lambda: self._app_aktion("starten")),
            ("Beenden", lambda: self._app_aktion("beenden")),
            ("App-Info am Handy", lambda: self._app_aktion("info")),
            ("Berechtigungen ...", lambda: self._app_aktion("rechte")),
            ("App-Details", lambda: self._app_aktion("details")),
            ("-", None),
            ("Paketname kopieren", lambda: self._baum_kopieren(self.app_liste)),
        ]))
        self.app_liste._tipp = ("Doppelklick startet die App. Strg+C kopiert den Paketnamen, "
                                "Rechtsklick öffnet ein Menü.")
        self.alle_apps: list[str] = []

        knoepfe = ttk.Frame(s)
        knoepfe.grid(row=1, column=1, sticky="ns", padx=(8, 0))
        spalten = [
            ("Grundlegend", [
                ("Starten", "starten", "TButton"), ("Beenden", "beenden", "TButton"),
                ("App-Info am Handy", "info", "TButton"),
                ("App-Details", "details", "TButton"),
                ("APK sichern", "sichern", "TButton"),
                ("Cache/Daten löschen", "leeren", "Gefahr.TButton"),
                ("Deinstallieren", "deinstallieren", "Gefahr.TButton"),
            ]),
            ("Tiefer", [
                ("Berechtigungen ...", "rechte", "TButton"),
                ("Deaktivieren", "deaktivieren", "Gefahr.TButton"),
                ("Aktivieren", "aktivieren", "TButton"),
                ("Für Nutzer entfernen", "entfernen", "Gefahr.TButton"),
                ("Wiederherstellen ...", "wiederherstellen", "TButton"),
                ("Akku-Optimierung aus", "akku_aus", "TButton"),
                ("Akku-Optimierung an", "akku_an", "TButton"),
                ("Hintergrund verbieten", "hg_aus", "TButton"),
                ("Hintergrund erlauben", "hg_an", "TButton"),
            ]),
        ]
        for spalte, (titel, eintraege) in enumerate(spalten):
            rahmen_k = ttk.LabelFrame(knoepfe, text=titel, padding=6)
            rahmen_k.grid(row=0, column=spalte, sticky="nsew", padx=(0, 6))
            for text, aktion, stil in eintraege:
                ttk.Button(rahmen_k, text=text, style=stil,
                           command=lambda a=aktion: self._app_aktion(a)).pack(fill="x", pady=1)
        ttk.Button(knoepfe, text="APK installieren ...",
                   command=self.apk_installieren).grid(row=1, column=0, columnspan=2,
                                                       sticky="ew", pady=(8, 0))

    # ---------- Reiter: Dateien ----------
    def _reiter_dateien(self, s) -> None:
        s.columnconfigure(0, weight=1)
        s.rowconfigure(1, weight=1)
        leiste = ttk.Frame(s)
        leiste.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Button(leiste, text="Hoch", command=self.datei_hoch).pack(side="left")
        ttk.Button(leiste, text="Speicher", command=lambda: self.datei_gehe("/sdcard")).pack(
            side="left", padx=4)
        self.var_pfad = tk.StringVar(value=self.datei_pfad)
        feld = ttk.Entry(leiste, textvariable=self.var_pfad)
        feld.pack(side="left", fill="x", expand=True, padx=4)
        feld.bind("<Return>", lambda _e: self.datei_gehe(self.var_pfad.get()))
        feld._tipp = "Pfad auf dem Handy. Eingeben oder einfügen und Eingabetaste drücken."

        ttk.Button(leiste, text="Neu laden",
                   command=lambda: self.datei_gehe(self.datei_pfad)).pack(side="left")

        rahmen = ttk.Frame(s)
        rahmen.grid(row=1, column=0, sticky="nsew")
        rahmen.columnconfigure(0, weight=1)
        rahmen.rowconfigure(0, weight=1)
        self.datei_liste = ttk.Treeview(rahmen, columns=("groesse", "datum"),
                                        height=10, selectmode="extended")
        self.datei_liste.heading("#0", text="Name")
        self.datei_liste.heading("groesse", text="Größe")
        self.datei_liste.heading("datum", text="Geändert")
        self.datei_liste.column("#0", width=380)
        self.datei_liste.column("groesse", width=100, anchor="e")
        self.datei_liste.column("datum", width=150)
        self.datei_liste.tag_configure("ordner", foreground=FARBE["akzent2"])
        self.datei_liste.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(rahmen, orient="vertical", command=self.datei_liste.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.datei_liste.configure(yscrollcommand=sb.set)
        self.datei_liste.bind("<Double-1>", self._datei_doppelklick)
        self.datei_liste.bind("<BackSpace>", lambda _e: self.datei_hoch())
        self.datei_liste.bind("<Control-c>", lambda _e: self._baum_kopieren(self.datei_liste))
        self.datei_liste.bind("<Control-v>", self._dateien_einfuegen)
        self.datei_liste.bind("<Control-a>", lambda _e: (self.datei_liste.selection_set(
            self.datei_liste.get_children()), "break")[1])
        self.datei_liste.bind("<Delete>", lambda _e: self.datei_loeschen())
        self.datei_liste.bind("<F2>", lambda _e: self.datei_umbenennen())
        self.datei_liste.bind("<Button-3>", lambda e: self._baum_menue(e, self.datei_liste, [
            ("Öffnen", lambda: self._datei_doppelklick(None)),
            ("Auf PC kopieren ...", self.datei_holen),
            ("-", None),
            ("Handy-Pfad kopieren", lambda: self._baum_kopieren(self.datei_liste)),
            ("Dateien vom PC einfügen", self._dateien_einfuegen),
            ("-", None),
            ("Umbenennen", self.datei_umbenennen),
            ("Löschen", self.datei_loeschen),
        ]))
        self.datei_liste._tipp = (
            "Doppelklick öffnet Ordner oder Datei. Strg+C kopiert die Handy-Pfade, Strg+V fügt "
            "im Dateimanager kopierte Dateien hier ein. Entf löscht, F2 benennt um, "
            "Rechtsklick öffnet ein Menü.")

        knoepfe = ttk.Frame(s)
        knoepfe.grid(row=1, column=1, sticky="ns", padx=(8, 0))
        for text, befehl, stil in [
            ("Auf PC kopieren ...", self.datei_holen, "TButton"),
            ("Am PC öffnen", self.datei_am_pc_oeffnen, "TButton"),
            ("Dateien hierher senden ...",
             lambda: self.dateien_senden(self.datei_pfad), "TButton"),
            ("Neuer Ordner", self.datei_neuer_ordner, "TButton"),
            ("Umbenennen", self.datei_umbenennen, "TButton"),
            ("Löschen", self.datei_loeschen, "Gefahr.TButton"),
        ]:
            ttk.Button(knoepfe, text=text, command=befehl, style=stil).pack(fill="x", pady=2)
        ttk.Separator(knoepfe).pack(fill="x", pady=8)
        ttk.Label(knoepfe, text="Schnellzugriff", style="Leise.TLabel").pack(anchor="w")
        for text in SCHNELLZUGRIFF:
            ttk.Button(knoepfe, text=text,
                       command=lambda n=text: self.schnellzugriff(n)).pack(fill="x", pady=1)

    # ---------- Reiter: Termux ----------
    def _reiter_termux(self, s) -> None:
        s.columnconfigure(0, weight=1)
        s.rowconfigure(2, weight=1)
        zeile = ttk.Frame(s)
        zeile.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(zeile, text="Befehl").pack(side="left")
        self.var_befehl = tk.StringVar()
        feld = ttk.Entry(zeile, textvariable=self.var_befehl)
        feld.pack(side="left", fill="x", expand=True, padx=6)
        feld.bind("<Return>", lambda _e: self.befehl_ausfuehren())
        feld.bind("<Up>", lambda _e: self._verlauf(-1))
        feld.bind("<Down>", lambda _e: self._verlauf(1))
        feld._tipp = ("Befehl für Termux. Eingabetaste führt aus, Pfeil hoch und runter "
                      "blättern im Verlauf.")
        ttk.Button(zeile, text="Ausführen", style="Akzent.TButton",
                   command=self.befehl_ausfuehren).pack(side="left")
        ttk.Button(zeile, text="Leeren",
                   command=lambda: self.termux_ausgabe.delete("1.0", "end")).pack(
            side="left", padx=(6, 0))
        self.befehl_verlauf: list[str] = []
        self.verlauf_pos = 0

        ttk.Label(s, text="Läuft in Termux per SSH. Pfeiltasten blättern im Verlauf.",
                  style="Leise.TLabel").grid(row=1, column=0, sticky="w", pady=(4, 4))
        self.termux_ausgabe = self._textfeld(s, hoehe=12)
        self.termux_ausgabe.grid(row=2, column=0, sticky="nsew")
        self.termux_ausgabe._tipp = "Ausgabe der Termux-Befehle. Markieren und Strg+C kopiert."


        seite = ttk.Frame(s)
        seite.grid(row=2, column=1, sticky="ns", padx=(8, 0))
        gruppen = [
            ("Termux:API", [
                ("Foto (Rückkamera)", lambda: self.kamera_foto(0)),
                ("Foto (Frontkamera)", lambda: self.kamera_foto(1)),
                ("Mikrofon 10 s aufnehmen", self.mikrofon),
                ("Standort", self.standort),
                ("Zwischenablage lesen", self.zwischenablage_lesen),
                ("Zwischenablage setzen", self.zwischenablage),
                ("Toast anzeigen", self.toast),
            ]),
            ("Daten (fragt Berechtigung)", [
                ("Benachrichtigungen lesen", self.benachrichtigungen_lesen),
                ("SMS lesen (20)", lambda: self._api("termux-sms-list -l 20")),
                ("SMS senden ...", self.sms_senden),
                ("Anrufliste (20)", lambda: self._api("termux-call-log -l 20")),
                ("Kontakte", lambda: self._api("termux-contact-list")),
            ]),
            ("Geräte", [
                ("WLAN-Verbindung", lambda: self._api("termux-wifi-connectioninfo")),
                ("WLAN-Scan", lambda: self._api("termux-wifi-scaninfo")),
                ("Sensoren auflisten", lambda: self._api("termux-sensor -l")),
                ("Lautstärken", lambda: self._api("termux-volume")),
                ("Wakelock aus", lambda: self._ssh_aktion("termux-wake-unlock",
                                                          "Wakelock aus.")),
                ("Pakete aktualisieren", lambda: self._api(
                    "yes | pkg upgrade 2>&1 | grep -v -e 'stable CLI interface' -e '^$' "
                    "| tail -20", timeout=900)),
                ("Alle API-Berechtigungen erteilen", self.alle_rechte),
            ]),
        ]
        for titel, eintraege in gruppen:
            rahmen = ttk.LabelFrame(seite, text=titel, padding=6)
            rahmen.pack(fill="x", pady=(0, 6))
            for text, befehl in eintraege:
                ttk.Button(rahmen, text=text, command=befehl).pack(fill="x", pady=1)

    # ---------- Reiter: System ----------
    def _reiter_system(self, s) -> None:
        for c in range(3):
            s.columnconfigure(c, weight=1, uniform="sy")
        a = lambda befehl, ok: (lambda: self._adb_aktion(befehl, ok))
        self._knopfgruppe(s, "Funk", [
            ("WLAN an", a("svc wifi enable", "WLAN an.")),
            ("WLAN aus", a("svc wifi disable", "WLAN aus.")),
            ("Mobile Daten an", a("svc data enable", "Mobile Daten an.")),
            ("Mobile Daten aus", a("svc data disable", "Mobile Daten aus.")),
            ("Bluetooth an", a("svc bluetooth enable", "Bluetooth an.")),
            ("Bluetooth aus", a("svc bluetooth disable", "Bluetooth aus.")),
            ("Flugmodus an", a("cmd connectivity airplane-mode enable", "Flugmodus an.")),
            ("Flugmodus aus", a("cmd connectivity airplane-mode disable",
                                "Flugmodus aus.")),
        ], spalten=2, zeile=0, spalte=0)
        self._knopfgruppe(s, "Ruhe und Ton", [
            ("Nicht stören an", a("cmd notification set_dnd on", "Nicht stören an.")),
            ("Nicht stören aus", a("cmd notification set_dnd off", "Nicht stören aus.")),
            ("Medien laut (15)", a("cmd media_session volume --stream 3 --set 15",
                                   "Medienlautstärke 15.")),
            ("Medien leise (3)", a("cmd media_session volume --stream 3 --set 3",
                                   "Medienlautstärke 3.")),
            ("Klingelton laut", a("cmd media_session volume --stream 2 --set 15",
                                  "Klingeltonlautstärke 15.")),
            ("Klingelton stumm", a("cmd media_session volume --stream 2 --set 0",
                                   "Klingelton stumm.")),
        ], spalten=2, zeile=0, spalte=1)
        self._knopfgruppe(s, "Informationen", [
            ("Systeminfo", self.systeminfo),
            ("Akku-Details", self.akku_details),
            ("Prozesse", lambda: self._adb_anzeigen(
                "Prozesse", "top -b -n 1 -m 40")),
            ("Netzwerk", lambda: self._adb_anzeigen(
                "Netzwerk", "ip -br addr; echo; dumpsys wifi 2>/dev/null | grep -m1 'mWifiInfo'")),
            ("Logcat speichern ...", self.logcat_speichern),
        ], zeile=0, spalte=2)
        self._knopfgruppe(s, "Verbindung", [
            ("Kabellos verbinden (WLAN-ADB)", self.wlan_adb),
            ("WLAN-ADB trennen", self.wlan_adb_trennen),
            ("Portweiterleitung erneuern", lambda: self._hg(
                lambda: self.melden(self.handy.port_weiterleiten()[1] or
                                    "Port 8022 weitergeleitet."))),
        ], zeile=1, spalte=0)
        self._knopfgruppe(s, "Neustart", [
            ("Handy neu starten", self.neustart, "Gefahr.TButton"),
            ("Handy ausschalten", self.ausschalten, "Gefahr.TButton"),
        ], zeile=1, spalte=1)

    # ======================================================================
    # Protokoll, Threads, Dialoge
    # ======================================================================
    def melden(self, text: str, art: str = "") -> None:
        """Thread-sicher ins Protokoll schreiben."""
        if not art:
            klein = text.lower()
            if klein.startswith(("fehler", "fehlgeschlagen")) or "nicht bereit" in klein:
                art = "fehler"
        self.meldungen.put(("log", (text, art)))

    def zeigen(self, titel: str, text: str) -> None:
        """Thread-sicher ein Ergebnisfenster öffnen."""
        self.meldungen.put(("fenster", (titel, text)))

    def termux_schreiben(self, text: str) -> None:
        self.meldungen.put(("termux", text))

    def _queue_abarbeiten(self) -> None:
        try:
            while True:
                art, wert = self.meldungen.get_nowait()
                if art == "log":
                    text, tag = wert
                    self.log.configure(state="normal")
                    self.log.insert("end", _dt.datetime.now().strftime("%H:%M:%S  "),
                                    "zeit")
                    self.log.insert("end", text + "\n", tag)
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif art == "status":
                    self._status_anzeigen(*wert)
                elif art == "fenster":
                    self._ergebnisfenster(*wert)
                elif art == "termux":
                    self.termux_ausgabe.insert("end", wert + "\n")
                    self.termux_ausgabe.see("end")
                elif art == "apps":
                    self.alle_apps = wert
                    self._apps_filtern()
                elif art == "dateien":
                    self._dateien_anzeigen(*wert)
                elif art == "anzeige":
                    hell, timeout = wert
                    if hell is not None:
                        self.var_hell.set(hell)
                    if timeout:
                        self.var_timeout.set(timeout)
                elif art == "aufruf":
                    wert()
                elif art == "shell":
                    self.shell_ausgabe.insert("end", wert + "\n")
                    self.shell_ausgabe.see("end")
                elif art == "logcat":
                    self._logcat_anfuegen(wert)
                elif art == "aufnahme_knopf":
                    self.knopf_aufnahme.configure(text=wert)
        except queue.Empty:
            pass
        self.after(100, self._queue_abarbeiten)

    def _status_anzeigen(self, geraet: str, akku: str, ssh: str, stufe: str) -> None:
        self.var_geraet.set(geraet)
        self.var_akku.set(akku)
        self.var_ssh.set(ssh)
        stil = {"gut": "Gut.TLabel", "warn": "Warn.TLabel",
                "fehler": "Fehler.TLabel"}.get(stufe, "TLabel")
        self.lbl_status["SSH/Termux"].configure(style=stil)
        self.lbl_status["Handy"].configure(
            style="TLabel" if stufe != "fehler" else "Fehler.TLabel")

    def _hg(self, funktion, fertig_text: str | None = None) -> None:
        """Führt eine Funktion im Hintergrund aus."""
        def laeufer():
            try:
                funktion()
                if fertig_text:
                    self.melden(fertig_text, "gut")
            except Exception as fehler:  # Fehler ins Protokoll statt Absturz
                self.melden(f"Fehler: {fehler}")
        threading.Thread(target=laeufer, daemon=True).start()

    def _groesse(self, breite: int, hoehe: int) -> str:
        """Fenstergröße passend zur Bildschirmskalierung (96 dpi = Faktor 1)."""
        f = max(1.0, self.winfo_fpixels("1i") / 96)
        b = min(int(breite * f), int(self.winfo_screenwidth() * 0.9))
        h = min(int(hoehe * f), int(self.winfo_screenheight() * 0.9))
        return f"{b}x{h}"

    def _dialog(self, titel: str) -> tk.Toplevel:
        fenster = tk.Toplevel(self, bg=FARBE["bg"])
        fenster.title(titel)
        fenster.transient(self)
        return fenster

    def _text_abfragen(self, titel: str, frage: str, vorgabe: str = "",
                       mehrzeilig: bool = True) -> str | None:
        fenster = self._dialog(titel)
        rahmen = ttk.Frame(fenster, padding=12)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text=frage).pack(anchor="w", pady=(0, 6))
        if mehrzeilig:
            feld = self._textfeld(rahmen, hoehe=5)
            feld.configure(width=50)
            feld.insert("1.0", vorgabe)
            lesen = lambda: feld.get("1.0", "end").strip()
        else:
            var = tk.StringVar(value=vorgabe)
            feld = ttk.Entry(rahmen, textvariable=var, width=50)
            feld.bind("<Return>", lambda _e: ok())
            lesen = lambda: var.get().strip()
        feld.pack(fill="both", expand=True)
        ergebnis: list[str | None] = [None]

        def ok():
            ergebnis[0] = lesen()
            fenster.destroy()
        knoepfe = ttk.Frame(rahmen)
        knoepfe.pack(fill="x", pady=(10, 0))
        ttk.Button(knoepfe, text="OK", style="Akzent.TButton", command=ok).pack(
            side="right")
        ttk.Button(knoepfe, text="Abbrechen", command=fenster.destroy).pack(
            side="right", padx=6)
        fenster.bind("<Escape>", lambda _e: fenster.destroy())
        feld.focus_set()
        fenster.grab_set()
        self.wait_window(fenster)
        return ergebnis[0] or None

    def _ergebnisfenster(self, titel: str, text: str) -> None:
        fenster = self._dialog(titel)
        fenster.geometry(self._groesse(900, 600))
        rahmen = ttk.Frame(fenster, padding=10)
        rahmen.pack(fill="both", expand=True)
        feld = self._textfeld(rahmen, hoehe=25)
        feld.pack(fill="both", expand=True)
        feld.insert("1.0", text or "(keine Ausgabe)")
        feld.focus_set()
        leiste = ttk.Frame(rahmen)
        leiste.pack(fill="x", pady=(8, 0))

        def kopieren():
            self.clipboard_clear()
            self.clipboard_append(feld.get("1.0", "end"))
            self.melden("In die PC-Zwischenablage kopiert.")

        def speichern():
            ziel = filedialog.asksaveasfilename(parent=fenster, defaultextension=".txt",
                                                initialfile=f"{titel}_{zeitstempel()}.txt")
            if ziel:
                Path(ziel).write_text(feld.get("1.0", "end"), encoding="utf-8")
                self.melden(f"Gespeichert: {ziel}", "gut")
        ttk.Button(leiste, text="Schließen", command=fenster.destroy).pack(side="right")
        ttk.Button(leiste, text="Speichern ...", command=speichern).pack(side="right",
                                                                         padx=6)
        ttk.Button(leiste, text="Kopieren", command=kopieren).pack(side="right")

    def _ja(self, frage: str) -> bool:
        return messagebox.askyesno(APP_TITEL, frage, parent=self)

    def _oeffnen(self, pfad: Path) -> None:
        Path(pfad).mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(pfad)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)

    # ======================================================================
    # Status und Verbinden
    # ======================================================================
    def _status_schleife(self) -> None:
        letzter = None
        letzte_serial = None
        while True:
            try:
                z = self.handy.zustand()
                if z == "device":
                    if letzter != "device" or self.handy.serial != letzte_serial:
                        self.melden(f"Handy erkannt ({self.handy.serial}).", "gut")
                        self.handy.port_weiterleiten()
                        if self.handy.ist_usb() and self.anlassen:
                            self.handy.bildschirm_anlassen(True)
                    letzte_serial = self.handy.serial
                    geraet = self.handy.modell()
                    if not self.handy.ist_usb():
                        geraet += "  [WLAN]"
                    akku = self.handy.akku()
                    self.ssh_bereit = self.handy.ssh_ok()
                    # Einmal je Verbindung automatisch verbinden, sobald entsperrt
                    if (not self.ssh_bereit and self.auto_versucht != self.handy.serial
                            and not self.verbinden_sperre.locked()
                            and not self.handy.gesperrt()):
                        self.auto_versucht = self.handy.serial
                        self.ssh_bereit = self._auto_verbinden()
                    if self.ssh_bereit:
                        ssh, stufe = "bereit", "gut"
                    else:
                        ssh, stufe = "nicht verbunden (siehe Einrichtung)", "warn"
                else:
                    self.auto_versucht = None
                    self.ssh_bereit = False
                    akku, ssh, stufe = "-", "-", "fehler"
                    if z == "unauthorized":
                        geraet = "Erlaubnis am Handy bestätigen (siehe Einrichtung)"
                    elif z.startswith("no permissions"):
                        geraet = "keine USB-Berechtigung am PC (siehe Einrichtung)"
                    elif z == "kein Gerät":
                        geraet = "nicht gefunden (siehe Einrichtung)"
                    else:
                        geraet = f"{z} (siehe Einrichtung)"
                if letzter == "device" and z != "device":
                    self.melden(f"Verbindung getrennt: {geraet}", "fehler")
                bereit = z == "device" and self.ssh_bereit
                if not bereit and (letzter is None or (z != letzter and z != "kein Gerät")):
                    # Beim Start oder beim Anstecken: Anleitung zeigen, wenn etwas fehlt
                    self.meldungen.put(("aufruf", self.einrichtung_oeffnen))
                letzter = z
                self.meldungen.put(("status", (geraet, akku, ssh, stufe)))
            except Exception as fehler:
                self.melden(f"Fehler in der Statusabfrage: {fehler}")
            time.sleep(5)

    def verbinden(self) -> None:
        if not self.verbinden_sperre.acquire(blocking=False):
            self.melden("Verbinden läuft bereits.")
            return

        def ablauf():
            try:
                self._verbinden_ablauf()
            finally:
                self.verbinden_sperre.release()
        self._hg(ablauf)

    def _warten(self, bedingung, sekunden: float, hinweis: str) -> bool:
        if bedingung():
            return True
        self.melden(hinweis)
        ende = time.time() + sekunden
        while time.time() < ende:
            time.sleep(1.5)
            if bedingung():
                return True
        return False

    def _verbinden_ablauf(self) -> None:
        h = self.handy
        if not self._warten(lambda: h.zustand() == "device", 90,
                            "Warte auf das Handy: USB-Kabel anstecken und "
                            "USB-Debugging erlauben ..."):
            self.melden("Fehler: Kein Handy gefunden. Abgebrochen.")
            return
        self.melden(f"Verbunden mit {h.modell()}.")

        h.wecken()
        if not self._warten(lambda: not h.gesperrt(), 120,
                            "Bitte das Handy entsperren ..."):
            self.melden("Fehler: Handy blieb gesperrt. Abgebrochen.")
            return
        if self.anlassen and h.ist_usb():
            h.bildschirm_anlassen(True)

        rc, out = h.port_weiterleiten()
        if rc != 0:
            self.melden(f"Fehler bei der Portweiterleitung: {out}")
            return
        oeffentlich = schluessel_sicherstellen()

        if h.ssh_ok():
            self._fertig()
            return

        if "package:" not in h.shell(f"pm path {TERMUX_PAKET}")[1]:
            self.melden("Fehler: Termux ist nicht installiert. Bitte Termux und Termux:API "
                        "aus derselben Quelle installieren (zum Beispiel F-Droid).")
            return
        self.melden("Starte Termux ...")
        h.termux_starten()
        if self._warten(h.ssh_ok, 8, "Warte auf sshd (Autostart) ..."):
            self._fertig()
            return

        self.melden("Öffne neue Termux-Sitzung und starte sshd ...")
        h.termux_neue_sitzung()
        time.sleep(2)
        if TERMUX_PAKET not in h.vordergrund_app():
            self.melden("Fehler: Termux ist nicht im Vordergrund. Bitte Termux öffnen "
                        "und erneut Verbinden drücken.")
            return
        h.tippen("sshd")
        if self._warten(h.ssh_ok, 8, "Warte auf sshd ..."):
            self._fertig()
            return

        self.melden("Ersteinrichtung: installiere openssh und trage den Schlüssel ein. "
                    "Das kann einige Minuten dauern ...")
        h.tippen(einrichtungs_befehl(oeffentlich))
        if self._warten(h.ssh_ok, 300, "Warte auf Abschluss der Einrichtung ..."):
            self._fertig()
        else:
            self.melden("Fehler: SSH ist nicht erreichbar. Bitte in Termux nachsehen, "
                        "ob eine Fehlermeldung steht.")

    def _fertig(self) -> None:
        self.ssh_bereit = True
        self.melden("SSH zu Termux steht. Alle Funktionen sind bereit.", "gut")

    def _anlassen_umschalten(self) -> None:
        an = self.anlassen = self.var_anlassen.get()
        self._hg(lambda: self.handy.bildschirm_anlassen(an),
                 "Bildschirm bleibt bei USB an." if an
                 else "Bildschirm geht wieder normal aus.")

    # ======================================================================
    # Allgemeine Aktionen
    # ======================================================================
    def _adb_aktion(self, befehl: str, ok_text: str | None = None,
                    timeout: float = 30) -> None:
        def ablauf():
            rc, out = self.handy.shell(befehl, timeout=timeout)
            if rc != 0 or re.search(r"Error|Exception|Unknown command|not found|"
                                    r"Permission denial", out or ""):
                self.melden(f"Fehler: {out or 'Code ' + str(rc)}")
            elif ok_text:
                self.melden(ok_text, "gut")
        self._hg(ablauf)

    def _adb_anzeigen(self, titel: str, befehl: str, timeout: float = 60) -> None:
        self.melden(f"Lese {titel} ...")
        self._hg(lambda: self.zeigen(titel, self.handy.shell(befehl, timeout=timeout)[1]))

    def _ssh_noetig(self) -> bool:
        if self.handy.ssh_ok():
            return True
        self.melden("SSH nicht bereit. Bitte zuerst Verbinden drücken.")
        return False

    def _ssh_aktion(self, befehl: str, ok_text: str | None = None,
                    timeout: float = 60) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            rc, out = self._ssh_api(befehl, timeout)
            if out:
                self.melden(out, "fehler" if rc else "")
            if rc == 0 and ok_text:
                self.melden(ok_text, "gut")
            elif rc != 0:
                self.melden(f"Fehlgeschlagen (Code {rc}).")
        self._hg(ablauf)

    def _api(self, befehl: str, timeout: float = 90) -> None:
        """termux-api-Befehl ausführen, Ergebnis in die Termux-Ausgabe schreiben."""
        self._zeige_reiter("Termux")

        def ablauf():
            if not self._ssh_noetig():
                return
            self.termux_schreiben(f"$ {befehl}")
            rc, out = self._ssh_api(befehl, timeout)
            self.termux_schreiben(json_schoen(out) or "(keine Ausgabe)")
            if rc != 0:
                self.termux_schreiben(f"[Code {rc}]")
        self._hg(ablauf)

    # ---------- Berechtigungen für Termux:API ----------
    @staticmethod
    def _fehlende_rechte(text: str) -> list[str]:
        if "grant the following permission" not in text:
            return []
        rechte = set(re.findall(r"android\.permission\.[A-Z_]+", text))
        if "android.permission.ACCESS_FINE_LOCATION" in rechte:
            # Termux:API fragt aus dem Hintergrund, das braucht zusätzlich diese Rechte
            rechte |= {"android.permission.ACCESS_COARSE_LOCATION",
                       "android.permission.ACCESS_BACKGROUND_LOCATION"}
        return sorted(rechte)

    def _rechte_erteilen(self, rechte: list[str], fragen: bool = True) -> bool:
        namen = "\n".join("  " + r.split(".")[-1] for r in rechte)
        if fragen and not self._ja_aus_thread(
                f"Termux:API fehlt eine Berechtigung:\n\n{namen}\n\nJetzt per ADB erteilen?"):
            self.melden("Berechtigung nicht erteilt.")
            return False
        alles_ok = True
        for r in rechte:
            rc, out = self.handy.shell(f"pm grant {TERMUX_API} {r}")
            kurz = r.split(".")[-1]
            if rc == 0:
                self.melden(f"Berechtigung erteilt: {kurz}", "gut")
            else:
                alles_ok = False
                self.melden(f"Fehler: {kurz} ließ sich nicht erteilen ({out}).")
        return alles_ok

    def _ssh_api(self, befehl: str, timeout: float = 60) -> tuple[int, str]:
        """SSH-Befehl; fehlt Termux:API eine Berechtigung, nachfragen und erneut versuchen."""
        rc, out = self.handy.ssh(befehl, timeout=timeout)
        rechte = self._fehlende_rechte(out)
        if rechte and self._rechte_erteilen(rechte):
            rc, out = self.handy.ssh(befehl, timeout=timeout)
        return rc, out

    def _bytes_api(self, befehl: str, gueltig, timeout: float = 60) -> bytes:
        daten = self.handy.ssh_bytes(befehl, timeout=timeout)
        if not gueltig(daten):
            rechte = self._fehlende_rechte(daten[:4000].decode("utf-8", "replace"))
            if rechte and self._rechte_erteilen(rechte):
                daten = self.handy.ssh_bytes(befehl, timeout=timeout)
        return daten

    def benachrichtigungen_lesen(self) -> None:
        def ablauf():
            _, liste = self.handy.shell("settings get secure enabled_notification_listeners")
            if TERMUX_API not in liste:
                self.melden("Termux:API hat keinen Benachrichtigungszugriff. Ohne ihn bleibt "
                            "der Befehl hängen.", "fehler")
                if self._ja_aus_thread(
                        "Termux:API darf die Benachrichtigungen noch nicht lesen.\n\n"
                        "Soll ich am Handy die Einstellungsseite „Benachrichtigungszugriff“ "
                        "öffnen? Dort Termux:API einschalten und danach den Knopf erneut "
                        "drücken.\n\nHinweis: Damit kann Termux:API alle Benachrichtigungen "
                        "lesen, auch Nachrichten und Bestätigungscodes."):
                    self.handy.shell("am start -a "
                                     "android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS")
                    self.melden("Einstellungsseite am Handy geöffnet.")
                return
            self._api("termux-notification-list", timeout=30)
        self._hg(ablauf)

    def zwischenablage_lesen(self) -> None:
        self._zeige_reiter("Termux")

        def ablauf():
            if not self._ssh_noetig():
                return
            rc, out = self.handy.ssh("timeout 15 termux-clipboard-get", timeout=30)
            self.termux_schreiben("$ termux-clipboard-get")
            if out.strip():
                self.termux_schreiben(out)
                return
            self.termux_schreiben(
                "(leer) Android erlaubt das Lesen der Zwischenablage nur der App im "
                "Vordergrund, Termux:API läuft im Hintergrund.\n"
                "Alternative: „Handy-Bildschirm anzeigen“ öffnen. Solange scrcpy läuft, "
                "landet alles, was du am Handy kopierst, automatisch in der "
                "PC-Zwischenablage (und umgekehrt mit Strg+V im scrcpy-Fenster).")
        self._hg(ablauf)

    def alle_rechte(self) -> None:
        namen = "\n".join("  " + r.split(".")[-1] for r in API_RECHTE)
        if self._ja("Termux:API diese Berechtigungen per ADB erteilen?\n\n" + namen +
                    "\n\nDamit funktionieren Kamera, Mikrofon, Standort, SMS, Anrufliste "
                    "und Kontakte ohne weitere Nachfrage."):
            self._hg(lambda: self._rechte_erteilen(API_RECHTE, fragen=False))

    # ---------- Schnellaktionen ----------
    def klingeln(self) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            _, uri = self.handy.shell("settings get system ringtone")
            uri = uri.split("?")[0].strip()
            pfad = ""
            if uri.startswith("content://"):
                _, zeile = self.handy.shell(
                    f"content query --uri {shlex.quote(uri)} --projection _data")
                if "_data=" in zeile:
                    pfad = zeile.split("_data=", 1)[1].split(",")[0].strip()
            if not pfad:
                _, liste = self.handy.shell(
                    "ls /system/media/audio/notifications | head -1")
                pfad = f"/system/media/audio/notifications/{liste.strip()}"
            self.melden(f"Klingle: {Path(pfad).name}")
            rc, out = self.handy.ssh(
                f"termux-media-player play {shlex.quote(pfad)}; sleep 6; "
                "termux-media-player stop", timeout=30)
            if rc != 0:
                self.melden(f"Fehler: {out or 'Abspielen fehlgeschlagen'}")
        self._hg(ablauf)

    def lampe(self) -> None:
        self.lampe_an = not self.lampe_an
        self._ssh_aktion(f"termux-torch {'on' if self.lampe_an else 'off'}",
                         "Taschenlampe an." if self.lampe_an else "Taschenlampe aus.")

    def benachrichtigung(self) -> None:
        text = self._text_abfragen("Benachrichtigung", "Text der Benachrichtigung:")
        if text:
            self._ssh_aktion("termux-notification --title 'Vom PC' --content "
                             + shlex.quote(text), "Benachrichtigung gesendet.")

    def vorlesen(self) -> None:
        text = self._text_abfragen("Vorlesen", "Was soll das Handy sagen?")
        if text:
            self._ssh_aktion("termux-tts-speak -l de " + shlex.quote(text),
                             "Vorgelesen.", timeout=180)

    def zwischenablage(self) -> None:
        text = self._text_abfragen("Zwischenablage", "Text für die Zwischenablage:")
        if text:
            self._ssh_aktion("termux-clipboard-set " + shlex.quote(text),
                             "Zwischenablage gesetzt.")

    def toast(self) -> None:
        text = self._text_abfragen("Toast", "Kurze Meldung auf dem Handy:",
                                   mehrzeilig=False)
        if text:
            self._ssh_aktion("termux-toast " + shlex.quote(text), "Meldung angezeigt.")

    def text_senden(self) -> None:
        text = self._text_abfragen("Text eingeben",
                                   "Text, der ins aktive Eingabefeld getippt wird:")
        if not text:
            return

        def ablauf():
            if text.isascii() and "\n" not in text and "%" not in text:
                self.handy.tippen(text, enter=False)
                self.melden("Text eingegeben.", "gut")
                return
            # Umlaute und Zeilenumbrüche über die Zwischenablage einfügen
            if not self._ssh_noetig():
                return
            rc, out = self.handy.ssh("termux-clipboard-set " + shlex.quote(text))
            if rc != 0:
                self.melden(f"Fehler: {out}")
                return
            self.handy.taste("KEYCODE_PASTE")
            self.melden("Text über die Zwischenablage eingefügt.", "gut")
        self._hg(ablauf)

    def url_oeffnen(self) -> None:
        url = self._text_abfragen("Internetadresse", "Adresse:", "https://",
                                  mehrzeilig=False)
        if url:
            self._adb_aktion("am start -a android.intent.action.VIEW -d "
                             + shlex.quote(url), "Adresse geöffnet.")

    def nummer_waehlen(self) -> None:
        nummer = self._text_abfragen("Nummer wählen",
                                     "Telefonnummer (öffnet die Telefon-App):",
                                     mehrzeilig=False)
        if nummer:
            nummer = "".join(z for z in nummer if z.isdigit() or z in "+*#")
            self._adb_aktion("am start -a android.intent.action.DIAL -d "
                             + shlex.quote("tel:" + nummer), "Telefon-App geöffnet.")

    def _codex_befehl(self) -> str | None:
        """Sucht Codex in Termux und in den proot-distro-Umgebungen (per SSH)."""
        rc, _ = self.handy.ssh("command -v codex", timeout=15)
        if rc == 0:
            return "cd ~/projekte 2>/dev/null; codex"
        _, umgebungen = self.handy.ssh(
            "ls $PREFIX/var/lib/proot-distro/containers "
            "$PREFIX/var/lib/proot-distro/installed-rootfs 2>/dev/null | "
            "grep -v -e '^/' -e ':$' -e '^$' | sort -u", timeout=15)
        for name in umgebungen.split():
            if not re.fullmatch(r"[\w.-]+", name):
                continue
            rc, _ = self.handy.ssh(f"proot-distro login {name} -- bash -lc "
                                   "'command -v codex' >/dev/null 2>&1", timeout=60)
            if rc == 0:
                return (f'proot-distro login {name} -- bash -lc '
                        '"cd ~/projekte 2>/dev/null; codex"')
        return None

    def _desktop_container(self) -> str | None:
        """Prüft die Voraussetzungen für den Desktop und liefert den Namen der
        proot-distro-Umgebung mit XFCE. Meldet Fehler selbst und liefert dann None."""
        h = self.handy
        if "package:" not in h.shell("pm path com.termux.x11")[1]:
            self.melden("Fehler: Die App Termux:X11 fehlt. Sie zeigt den Desktop auf "
                        "dem Handy an (github.com/termux/termux-x11, Releases).")
            return None
        rc, _ = h.ssh("command -v termux-x11 && command -v pulseaudio", timeout=15)
        if rc != 0:
            self.melden("Fehler: In Termux fehlen Pakete. Dort ausführen: "
                        "pkg install x11-repo && pkg install termux-x11-nightly "
                        "pulseaudio")
            return None
        _, gefunden = h.ssh(
            "ls -d $PREFIX/var/lib/proot-distro/containers/*/rootfs/usr/bin/startxfce4 "
            "$PREFIX/var/lib/proot-distro/installed-rootfs/*/usr/bin/startxfce4 "
            "2>/dev/null", timeout=15)
        m = re.search(r"/(?:containers|installed-rootfs)/([\w.-]+)/", gefunden)
        if not m:
            self.melden("Fehler: Kein proot-distro-Linux mit XFCE gefunden. Zum Beispiel "
                        "in Debian installieren: apt install xfce4 xfce4-terminal "
                        "dbus-x11")
            return None
        return m.group(1)

    def _datei_nach_termux(self, inhalt: str, ziel: str) -> bool:
        """Schreibt Text per scp in eine Datei in Termux (Pfad relativ zu ~)."""
        lokal = Path(tempfile.gettempdir()) / "handy-steuerung-datei.tmp"
        lokal.write_text(inhalt, encoding="utf-8")
        rc, _ = ausfuehren(["scp", "-q", "-P", str(SSH_PORT)] + self.handy.ssh_optionen() +
                           ["-o", "BatchMode=yes", str(lokal), f"localhost:{ziel}"],
                           timeout=30)
        lokal.unlink(missing_ok=True)
        return rc == 0

    def desktop_starten(self) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            h = self.handy
            container = self._desktop_container()
            if not container:
                return
            self._datei_nach_termux(DESKTOP_SKRIPT.replace("CONTAINER", container),
                                    "desktop-start.sh")
            h.wecken()
            rc, out = h.ssh("bash ~/desktop-start.sh", timeout=60)
            self.melden((out or "Desktop gestartet.") + f" (Linux: {container})",
                        "gut" if rc == 0 else "fehler")
            if self._prozessgrenze_aktiv():
                self.melden("Hinweis: Die Android-Prozessgrenze ist aktiv. Bei größeren "
                            "Programmen kann Android Termux-Prozesse beenden. Abhilfe im "
                            "Einrichtungs-Assistenten.", "fehler")
        self._hg(ablauf)

    def desktop_beenden(self) -> None:
        # Klammer im Muster, damit pkill nicht den eigenen SSH-Befehl trifft
        self._ssh_aktion("pkill -f 'handy-sitzun[g]'; pkill -f 'handy-anmeldun[g]'; "
                         "pkill -f 'xfce4-sessio[n]'; pkill -f 'termux-x1[1] .*:0'; "
                         "am broadcast -a com.termux.x11.ACTION_STOP -p com.termux.x11 "
                         ">/dev/null 2>&1; true", "Linux-Desktop beendet.")

    def desktop_symbol(self) -> None:
        if not self._ja("Ein Symbol auf dem Handy einrichten, das den Linux-Desktop direkt "
                        "startet?\n\nDazu wird bei Bedarf die App Termux:Widget von F-Droid "
                        "(f-droid.org) installiert. Termux bekommt außerdem das Recht, über "
                        "anderen Apps einzublenden. Ohne dieses Recht kann das Symbol "
                        "Termux:X11 nicht öffnen."):
            return

        def ablauf():
            if not self._ssh_noetig():
                return
            h = self.handy
            container = self._desktop_container()
            if not container:
                return
            if "package:" not in h.shell(f"pm path {WIDGET_PAKET}")[1]:
                try:
                    ziel = Path(tempfile.gettempdir()) / f"{WIDGET_PAKET}.apk"
                    self.melden("Lade Termux:Widget von F-Droid ...")
                    herunterladen(fdroid_apk_url(WIDGET_PAKET), ziel, self.melden)
                    self.melden("Installiere Termux:Widget auf dem Handy ...")
                    _, out = h.adb_cmd("install", "-r", str(ziel), timeout=900)
                    ziel.unlink(missing_ok=True)
                except Exception as fehler:
                    self.melden(f"Fehler beim Herunterladen: {fehler}")
                    return
                if "Success" not in out:
                    if "UPDATE_INCOMPATIBLE" in out or "SIGNATURES" in out:
                        self.melden("Fehler: Termux:Widget muss aus derselben Quelle stammen "
                                    "wie Termux. Bitte die vorhandene Version am Handy "
                                    "deinstallieren.")
                    else:
                        self.melden(f"Fehler bei der Installation: {out[-300:]}")
                    return
            name = f"{container.capitalize()}-Desktop"
            h.ssh("mkdir -p ~/.shortcuts/tasks ~/.shortcuts/icons && "
                  "chmod 700 ~/.shortcuts ~/.shortcuts/tasks ~/.shortcuts/icons", timeout=15)
            if not self._datei_nach_termux(DESKTOP_SKRIPT.replace("CONTAINER", container),
                                           f".shortcuts/tasks/{name}"):
                self.melden("Fehler: Das Startskript ließ sich nicht nach Termux kopieren.")
                return
            # Bild fürs Symbol: Logo aus der Linux-Umgebung, falls vorhanden. Das rote
            # Emblem zuerst, weil Samsung weißen Logos eine weiße Fläche unterlegt.
            h.ssh(f"chmod 700 ~/.shortcuts/tasks/{name}; "
                  "for r in $PREFIX/var/lib/proot-distro/containers/" + container + "/rootfs "
                  "$PREFIX/var/lib/proot-distro/installed-rootfs/" + container + "; do "
                  "for b in usr/share/icons/desktop-base/256x256/emblems/emblem-debian.png "
                  "usr/share/desktop-base/debian-logos/logo-256.png "
                  "usr/share/pixmaps/debian-logo.png; do "
                  f"[ -f $r/$b ] && cp $r/$b ~/.shortcuts/icons/{name}.png && exit 0; "
                  "done; done; true", timeout=15)
            h.shell("appops set com.termux SYSTEM_ALERT_WINDOW allow")
            # Einmal öffnen, damit Termux:Widget seine Liste neu einliest
            h.shell(f"am start -n {WIDGET_PAKET}/.activities.TermuxWidgetLauncherActivity")
            time.sleep(2)
            h.taste("KEYCODE_HOME")
            self.melden(f"Symbol „{name}“ ist vorbereitet. Am Handy noch auf den Startbildschirm "
                        "legen: lange auf eine freie Stelle drücken, „Widgets“, "
                        "„Termux:Widget“, das Widget „Termux shortcut“ auf den Startbildschirm "
                        f"ziehen und „{name}“ antippen.", "gut")
        self._hg(ablauf)

    def _prozessgrenze_aktiv(self) -> bool:
        """True, wenn Android die Zahl der Termux-Hintergrundprozesse begrenzt."""
        aus = self.handy.shell("settings get global "
                               "settings_enable_monitor_phantom_procs")[1].strip()
        maximum = self.handy.shell("device_config get activity_manager "
                                   "max_phantom_processes")[1].strip()
        return not (aus == "false" or (maximum.isdigit() and int(maximum) > 1000))

    def prozessgrenze_aufheben(self) -> None:
        if not self._ja("Die Android-Grenze für Hintergrundprozesse aufheben?\n\nAndroid "
                        "erlaubt Apps sonst nur 32 Hintergrundprozesse und beendet Termux-"
                        "Programme (SSH, Codex, Linux-Desktop) ohne Vorwarnung. Das ist die "
                        "Entwickleroption „Einschränkungen für untergeordnete Prozesse "
                        "deaktivieren“ und lässt sich dort jederzeit zurücknehmen."):
            return
        self._adb_aktion(
            "settings put global settings_enable_monitor_phantom_procs false; "
            "device_config set_sync_disabled_for_tests persistent; "
            "device_config put activity_manager max_phantom_processes 2147483647",
            "Prozessgrenze aufgehoben.")
        self._nach_aktion_pruefen()

    def codex_starten(self) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            befehl = getattr(self, "codex_befehl", None)
            if not befehl:
                self.melden("Suche Codex in Termux ...")
                befehl = self._codex_befehl()
                if not befehl:
                    self.melden("Fehler: Codex wurde weder in Termux noch in einer "
                                "proot-distro-Umgebung gefunden.")
                    return
                self.codex_befehl = befehl
            h = self.handy
            h.wecken()
            if h.gesperrt():
                self.melden("Fehler: Das Handy ist gesperrt. Bitte entsperren und erneut "
                            "„Codex starten“ drücken.")
                return
            h.termux_starten()
            time.sleep(1.5)
            h.termux_neue_sitzung()
            time.sleep(1.5)
            if TERMUX_PAKET not in h.vordergrund_app():
                self.melden("Fehler: Termux ist nicht im Vordergrund. Bitte Termux öffnen "
                            "und erneut versuchen.")
                return
            h.tippen(befehl)
            self.melden("Codex startet in einer neuen Termux-Sitzung auf dem Handy.", "gut")
        self._hg(ablauf)

    def neue_sitzung(self) -> None:
        def ablauf():
            self.handy.termux_starten()
            time.sleep(1.5)
            self.handy.termux_neue_sitzung()
        self._hg(ablauf, "Neue Termux-Sitzung geöffnet.")

    # ---------- Bildschirm ----------
    def scrcpy(self, extra: list[str] | None = None) -> subprocess.Popen | None:
        programm = finde_scrcpy()
        if not programm:
            messagebox.showerror(APP_TITEL, "scrcpy ist nicht installiert.", parent=self)
            return None
        if not self.handy.serial:
            self.melden("Fehler: Kein Handy verbunden.")
            return None
        argumente = [programm, "-s", self.handy.serial, "--stay-awake"] + (extra or [])
        if any(a.startswith(("--no-video", "--no-control", "--video-source=camera",
                             "--new-display")) for a in argumente):
            # scrcpy kann ohne Steuerung den Bildschirm nicht wach halten
            argumente.remove("--stay-awake")
        umgebung = dict(os.environ, ADB=self.handy.adb)
        log = Path(tempfile.gettempdir()) / f"handy-steuerung-scrcpy-{time.time_ns()}.log"
        prozess = subprocess.Popen(argumente, env=umgebung, stdout=open(log, "w"),
                                   stderr=subprocess.STDOUT, start_new_session=True)
        self.melden("scrcpy gestartet " + (" ".join(extra) if extra else "") +
                    ". Rechtsklick = Zurück, Mittelklick = Home.")

        def pruefen():
            time.sleep(4)
            if prozess.poll() not in (None, 0):
                fehler = [z for z in log.read_text(errors="replace").splitlines()
                          if "ERROR" in z and "VAAPI" not in z and "VA-API" not in z]
                self.melden("Fehler bei scrcpy: " + (fehler[-1] if fehler else
                                                      f"Code {prozess.returncode}"))
                if prozess is self.aufnahme:
                    self.aufnahme = None
                    self.meldungen.put(("aufnahme_knopf", "Bildschirmaufnahme starten"))
        threading.Thread(target=pruefen, daemon=True).start()
        return prozess

    def screenshot(self) -> None:
        def ablauf():
            ziel = SCREENSHOT_ORDNER / f"handy_{zeitstempel()}.png"
            if self.handy.screenshot(ziel):
                self.melden(f"Screenshot gespeichert: {ziel}", "gut")
                subprocess.Popen(["xdg-open", str(ziel)], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            else:
                self.melden("Fehler: Screenshot fehlgeschlagen (gesperrt oder getrennt?).")
        self._hg(ablauf)

    def aufnahme_umschalten(self) -> None:
        if self.aufnahme and self.aufnahme.poll() is None:
            self.aufnahme.send_signal(signal.SIGINT)
            self.aufnahme = None
            self.knopf_aufnahme.configure(text="Bildschirmaufnahme starten")
            self.melden(f"Aufnahme beendet und gespeichert in {AUFNAHME_ORDNER}.", "gut")
            return
        AUFNAHME_ORDNER.mkdir(parents=True, exist_ok=True)
        ziel = AUFNAHME_ORDNER / f"handy_{zeitstempel()}.mp4"
        self.aufnahme = self.scrcpy(["--no-window", f"--record={ziel}"])
        if self.aufnahme:
            self.knopf_aufnahme.configure(text="Aufnahme stoppen")
            self.melden(f"Aufnahme läuft (mit Ton): {ziel.name}")

    def helligkeit_setzen(self) -> None:
        wert = int(self.var_hell.get())
        self._adb_aktion("settings put system screen_brightness_mode 0; "
                         f"settings put system screen_brightness {wert}",
                         f"Helligkeit {wert}.")

    def timeout_setzen(self) -> None:
        text = self.var_timeout.get()
        zahl, einheit = text.split()
        ms = int(zahl) * (1000 if einheit == "s" else 60000)
        self._adb_aktion(f"settings put system screen_off_timeout {ms}",
                         f"Bildschirm geht nach {text} aus.")

    def anzeige_lesen(self) -> None:
        def ablauf():
            _, hell = self.handy.shell("settings get system screen_brightness")
            _, ms = self.handy.shell("settings get system screen_off_timeout")
            hell_wert = int(hell) if hell.strip().isdigit() else None
            timeout = None
            if ms.strip().isdigit():
                sek = int(ms) // 1000
                timeout = f"{sek} s" if sek < 60 else f"{sek // 60} min"
            self.meldungen.put(("anzeige", (hell_wert, timeout)))
            self.melden(f"Helligkeit {hell.strip()}, Bildschirm aus nach "
                        f"{timeout or ms.strip()}.")
        self._hg(ablauf)

    def terminal_oeffnen(self) -> None:
        ssh_befehl = (["ssh", "-p", str(SSH_PORT)] + self.handy.ssh_optionen() +
                      ["localhost"])
        for terminal in (["gnome-terminal", "--"], ["x-terminal-emulator", "-e"],
                         ["xterm", "-e"]):
            if shutil.which(terminal[0]):
                subprocess.Popen(terminal + ssh_befehl, start_new_session=True)
                self.melden("SSH-Terminal geöffnet.")
                return
        messagebox.showerror(APP_TITEL, "Kein Terminalprogramm gefunden.", parent=self)

    # ---------- Termux ----------
    def befehl_ausfuehren(self) -> None:
        befehl = self.var_befehl.get().strip()
        if not befehl:
            return
        if not self.befehl_verlauf or self.befehl_verlauf[-1] != befehl:
            self.befehl_verlauf.append(befehl)
        self.verlauf_pos = len(self.befehl_verlauf)
        self.var_befehl.set("")
        self._api(befehl, timeout=300)

    def _verlauf(self, schritt: int) -> str:
        if self.befehl_verlauf:
            self.verlauf_pos = max(0, min(len(self.befehl_verlauf),
                                          self.verlauf_pos + schritt))
            self.var_befehl.set(self.befehl_verlauf[self.verlauf_pos]
                                if self.verlauf_pos < len(self.befehl_verlauf) else "")
        return "break"

    def kamera_foto(self, kamera: int) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            self.melden("Mache ein Foto ...")
            daten = self._bytes_api(
                f"f=$TMPDIR/pc_foto.jpg; rm -f $f; m=$(termux-camera-photo -c {kamera} $f "
                "2>&1); [ -s $f ] || { echo \"$m\"; exit 1; }; cat $f; rm -f $f",
                lambda d: d.startswith(b"\xff\xd8"), 60)
            if not daten.startswith(b"\xff\xd8"):
                self.melden("Fehler: Kein Foto erhalten (Kamera-Berechtigung für "
                            "Termux:API erteilt?).")
                return
            ziel = HANDY_ORDNER / f"kamera_{zeitstempel()}.jpg"
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_bytes(daten)
            self.melden(f"Foto gespeichert: {ziel}", "gut")
            subprocess.Popen(["xdg-open", str(ziel)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        self._hg(ablauf)

    def mikrofon(self) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            self.melden("Nehme 10 Sekunden über das Handy-Mikrofon auf ...")
            daten = self._bytes_api(
                "f=$TMPDIR/pc_ton.m4a; rm -f $f; m=$(termux-microphone-record -f $f -l 10 "
                "2>&1); case \"$m\" in *rant*|*rror*) echo \"$m\"; exit 1;; esac; "
                "sleep 12; cat $f; rm -f $f", lambda d: len(d) >= 1000, 60)
            if len(daten) < 1000:
                self.melden("Fehler: Keine Aufnahme erhalten (Mikrofon-Berechtigung?).")
                return
            ziel = AUFNAHME_ORDNER / f"mikrofon_{zeitstempel()}.m4a"
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_bytes(daten)
            self.melden(f"Aufnahme gespeichert: {ziel}", "gut")
        self._hg(ablauf)

    def standort(self) -> None:
        def ablauf():
            if not self._ssh_noetig():
                return
            self.melden("Frage den Standort ab (bis zu 60 s) ...")
            rc, out = self._ssh_api("termux-location -p network -r once", 90)
            try:
                d = json.loads(out)
                lat, lon = d["latitude"], d["longitude"]
            except (ValueError, KeyError, TypeError):
                self.melden(f"Fehler: Kein Standort ({out or 'keine Antwort'}).")
                return
            self.melden(f"Standort: {lat:.5f}, {lon:.5f} (Genauigkeit "
                        f"{d.get('accuracy', 0):.0f} m)", "gut")
            if self._ja_aus_thread("Standort in der Karte im Browser öffnen?"):
                subprocess.Popen(["xdg-open",
                                  f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}"
                                  f"#map=16/{lat}/{lon}"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._hg(ablauf)

    def _ja_aus_thread(self, frage: str) -> bool:
        """Ja/Nein-Frage aus einem Hintergrund-Thread im Hauptthread stellen."""
        ergebnis = queue.Queue()
        self.after(0, lambda: ergebnis.put(self._ja(frage)))
        return ergebnis.get()

    def sms_senden(self) -> None:
        nummer = self._text_abfragen("SMS senden", "Empfänger (Telefonnummer):",
                                     mehrzeilig=False)
        if not nummer:
            return
        text = self._text_abfragen("SMS senden", f"Text an {nummer}:")
        if not text or not self._ja(f"SMS wirklich an {nummer} senden?\n\n{text}"):
            return
        self._ssh_aktion(f"termux-sms-send -n {shlex.quote(nummer)} {shlex.quote(text)}",
                         "SMS gesendet.")

    # ---------- Info und System ----------
    def systeminfo(self) -> None:
        def ablauf():
            h = self.handy
            befehle = [
                ("Modell", "getprop ro.product.model"),
                ("Hersteller", "getprop ro.product.manufacturer"),
                ("Android", "getprop ro.build.version.release"),
                ("Sicherheitspatch", "getprop ro.build.version.security_patch"),
                ("Build", "getprop ro.build.display.id"),
                ("Prozessor", "getprop ro.soc.model"),
                ("Seriennummer", "getprop ro.serialno"),
                ("Laufzeit", "uptime"),
                ("Bildschirm", "wm size; wm density"),
                ("Arbeitsspeicher", "grep -E 'MemTotal|MemAvailable' /proc/meminfo"),
                ("Speicher", "df -h /data | tail -1"),
                ("IP-Adressen", "ip -br addr | grep -v '^lo'"),
            ]
            zeilen = []
            for name, befehl in befehle:
                out = h.shell(befehl, timeout=15)[1]
                zeilen.append(f"{name}:\n  " + out.replace("\n", "\n  "))
            zeilen.append(f"Akku:\n  {h.akku()}")
            self.zeigen("Systeminfo", "\n\n".join(zeilen))
        self._hg(ablauf)

    def akku_details(self) -> None:
        def ablauf():
            w = self.handy.akku_werte()
            status = {"1": "unbekannt", "2": "lädt", "3": "entlädt",
                      "4": "lädt nicht", "5": "voll"}.get(w.get("status", ""), "?")
            # Gesundheitswerte laut Android BatteryManager
            gesund = {"1": "unbekannt", "2": "gut", "3": "überhitzt", "4": "defekt",
                      "5": "Überspannung", "7": "zu kalt"}.get(w.get("health", ""), "?")
            temp = w.get("temperature", "0")
            spannung = w.get("voltage", "0")
            text = (f"Ladestand:     {w.get('level', '?')} %\n"
                    f"Status:        {status}\n"
                    f"Zustand:       {gesund}\n"
                    f"Temperatur:    {int(temp) / 10 if temp.isdigit() else '?'} °C\n"
                    f"Spannung:      {int(spannung) / 1000 if spannung.isdigit() else '?'} V\n"
                    f"Technik:       {w.get('technology', '?')}\n"
                    f"USB-Strom:     {w.get('USB powered', '?')}\n"
                    f"Kabellos:      {w.get('Wireless powered', '?')}\n\n"
                    "Rohdaten:\n" + "\n".join(f"  {k}: {v}" for k, v in w.items()))
            self.zeigen("Akku", text)
        self._hg(ablauf)

    def logcat_speichern(self) -> None:
        ziel = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                            initialfile=f"logcat_{zeitstempel()}.txt")
        if not ziel:
            return

        def ablauf():
            rc, out = self.handy.adb_cmd("logcat", "-d", "-t", "5000", timeout=60)
            Path(ziel).write_text(out, encoding="utf-8")
            self.melden(f"Logcat gespeichert: {ziel}", "gut")
        self._hg(ablauf)

    def wlan_adb(self) -> None:
        def ablauf():
            h = self.handy
            if not h.ist_usb():
                self.melden("Bereits kabellos verbunden.")
                return
            _, out = h.shell("ip -f inet addr show wlan0")
            ip = ""
            for z in out.splitlines():
                z = z.strip()
                if z.startswith("inet "):
                    ip = z.split()[1].split("/")[0]
            if not ip:
                self.melden("Fehler: Das Handy hat keine WLAN-Adresse.")
                return
            h.adb_cmd("tcpip", "5555")
            time.sleep(3)
            rc, out = ausfuehren([h.adb, "connect", f"{ip}:5555"], timeout=20)
            if "connected" in out:
                self.melden(f"Kabellos verbunden mit {ip}:5555. Das USB-Kabel kann ab. "
                            "SSH und Port 8022 laufen weiter über ADB.", "gut")
            else:
                self.melden(f"Fehler: {out}")
        self._hg(ablauf)

    def wlan_adb_trennen(self) -> None:
        def ablauf():
            rc, out = ausfuehren([self.handy.adb, "disconnect"], timeout=10)
            self.handy.serial = None
            self.melden(out or "Getrennt.")
        self._hg(ablauf)

    def neustart(self) -> None:
        if self._ja("Handy wirklich neu starten?\n\nLaufende Termux-Sitzungen "
                    "(zum Beispiel Codex) werden dabei beendet."):
            self._hg(lambda: self.handy.adb_cmd("reboot"), "Handy startet neu.")

    def ausschalten(self) -> None:
        if self._ja("Handy wirklich ausschalten?\n\nEinschalten geht danach nur am "
                    "Handy selbst."):
            self._hg(lambda: self.handy.shell("reboot -p"), "Handy wird ausgeschaltet.")

    # ======================================================================
    # Apps
    # ======================================================================
    def apps_laden(self) -> None:
        system = self.var_systemapps.get()

        def liste(optionen: str) -> set[str]:
            # --user 0: sonst Fehler beim Sicheren Ordner (eigener Nutzer ohne Zugriff)
            _, out = self.handy.shell(f"pm list packages --user 0 {optionen}", timeout=30)
            return {z.split(":", 1)[1].strip() for z in out.splitlines()
                    if z.startswith("package:")}

        def zustaende() -> dict[str, str]:
            """enabled-Wert je Paket für Nutzer 0 (2/3 = aus, 4 = ruht bis zur Nutzung)."""
            _, out = self.handy.shell("dumpsys package packages | grep -E "
                                      "'^  Package \\[|^    User 0:'", timeout=60)
            werte, paket = {}, None
            for z in out.splitlines():
                m = re.match(r"\s*Package \[([^\]]+)\]", z)
                if m:
                    paket = m.group(1)
                elif paket and "User 0:" in z:
                    e = re.search(r"enabled=(\d)", z)
                    werte[paket] = e.group(1) if e else "0"
            return werte

        def ablauf():
            pakete = liste("" if system else "-3")
            sys_apps = liste("-s") if system else set()
            enabled = zustaende()
            status = {}
            for p in pakete:
                teile = ["System" if p in sys_apps else "Nutzer"]
                e = enabled.get(p, "0")
                if e in ("2", "3"):
                    teile.append("deaktiviert")
                elif e == "4":
                    teile.append("ruht bis zur Nutzung")
                status[p] = ", ".join(teile)
            self.app_status = status
            self.meldungen.put(("apps", sorted(pakete)))
        self._hg(ablauf)

    def _apps_filtern(self) -> None:
        suche = self.var_app_filter.get().lower()
        self.app_liste.delete(*self.app_liste.get_children())
        treffer = [p for p in self.alle_apps if suche in p.lower()]
        for p in treffer:
            status = self.app_status.get(p, "")
            self.app_liste.insert("", "end", iid=p, values=(p, status),
                                  tags=("aus",) if "deaktiviert" in status else ())
        self.lbl_apps.configure(text=f"{len(treffer)} von {len(self.alle_apps)} Apps")

    def _app_aktion(self, aktion: str) -> None:
        if aktion == "wiederherstellen":
            self.app_wiederherstellen()
            return
        auswahl = self.app_liste.selection()
        if not auswahl:
            self.melden("Bitte zuerst eine App auswählen.")
            return
        p = auswahl[0]
        q = shlex.quote(p)
        if aktion == "starten":
            self._hg(lambda: self.handy.app_starten(p), f"{p} gestartet.")
        elif aktion == "beenden":
            self._adb_aktion(f"am force-stop {q}", f"{p} beendet.")
        elif aktion == "info":
            self._adb_aktion("am start -a android.settings.APPLICATION_DETAILS_SETTINGS "
                             f"-d package:{q}", f"App-Info von {p} geöffnet.")
        elif aktion == "sichern":
            ziel = filedialog.askdirectory(parent=self, title="Zielordner für die APK")
            if ziel:
                self._hg(lambda: self._apk_sichern(p, Path(ziel)))
        elif aktion == "leeren":
            if self._ja(f"Alle Daten von {p} löschen?\n\nDie App ist danach wie "
                        "frisch installiert, Anmeldungen und Einstellungen sind weg."):
                self._adb_aktion(f"pm clear {q}", f"Daten von {p} gelöscht.")
        elif aktion == "details":
            self._adb_anzeigen(f"Details {p}", (
                f"dumpsys package {q} | grep -E 'versionName|versionCode|firstInstallTime|"
                f"lastUpdateTime|installerPackageName|targetSdk|minSdk|dataDir|codePath' "
                f"| sort -u; echo; echo 'App-Ops:'; appops get {q}; echo; "
                f"echo 'Standby-Gruppe:'; am get-standby-bucket {q}; echo; "
                f"dumpsys meminfo {q} | grep -E 'TOTAL|Java Heap|Native Heap' | head -5"))
        elif aktion == "rechte":
            self._hg(lambda: self._rechte_dialog_laden(p))
        elif aktion == "deaktivieren":
            if self._ja(f"{p} deaktivieren?\n\nDie App verschwindet vom Startbildschirm "
                        "und läuft nicht mehr, bis du sie wieder aktivierst."):
                self._app_befehl(f"pm disable-user --user 0 {q}", f"{p} deaktiviert.")
        elif aktion == "aktivieren":
            self._app_befehl(f"pm enable {q}", f"{p} aktiviert.")
        elif aktion == "entfernen":
            if self._ja(f"{p} für deinen Nutzer entfernen?\n\nDas geht auch bei "
                        "vorinstallierten Apps. Die App bleibt im System und lässt sich mit "
                        "„Wiederherstellen“ zurückholen. Entfernte Systemapps können "
                        "Funktionen des Handys stören."):
                self._app_befehl(f"pm uninstall -k --user 0 {q}", f"{p} entfernt.")
        elif aktion == "akku_aus":
            self._adb_aktion(f"dumpsys deviceidle whitelist +{q}",
                             f"{p} ist von der Akku-Optimierung ausgenommen.")
        elif aktion == "akku_an":
            self._adb_aktion(f"dumpsys deviceidle whitelist -{q}",
                             f"{p} wird wieder akku-optimiert.")
        elif aktion == "hg_aus":
            self._adb_aktion(f"cmd appops set {q} RUN_ANY_IN_BACKGROUND ignore",
                             f"{p} darf nicht mehr im Hintergrund laufen.")
        elif aktion == "hg_an":
            self._adb_aktion(f"cmd appops set {q} RUN_ANY_IN_BACKGROUND allow",
                             f"{p} darf wieder im Hintergrund laufen.")
        elif aktion == "deinstallieren":
            if self._ja(f"{p} wirklich deinstallieren?"):
                def ablauf():
                    rc, out = self.handy.adb_cmd("uninstall", p, timeout=60)
                    if "Success" in out:
                        self.melden(f"{p} deinstalliert.", "gut")
                        self.apps_laden()
                    else:
                        self.melden(f"Fehler: {out}")
                self._hg(ablauf)

    def _apk_sichern(self, paket: str, ziel: Path) -> None:
        _, out = self.handy.shell(f"pm path {shlex.quote(paket)}")
        pfade = [z.split(":", 1)[1].strip() for z in out.splitlines()
                 if z.startswith("package:")]
        if not pfade:
            self.melden(f"Fehler: Keine APK für {paket} gefunden.")
            return
        ordner = ziel / paket
        ordner.mkdir(parents=True, exist_ok=True)
        for pfad in pfade:
            self.handy.adb_cmd("pull", pfad, str(ordner / Path(pfad).name), timeout=600)
        self.melden(f"{len(pfade)} APK-Datei(en) gesichert in {ordner}", "gut")

    def apk_installieren(self) -> None:
        dateien = filedialog.askopenfilenames(
            parent=self, title="APK installieren",
            filetypes=[("Android-Apps", "*.apk"), ("Alle Dateien", "*")])
        if not dateien:
            return

        def ablauf():
            if len(dateien) > 1 and self._ja_aus_thread(
                    "Mehrere APKs gewählt. Sind das Teile einer einzigen App "
                    "(Split-APKs)?"):
                rc, out = self.handy.adb_cmd("install-multiple", "-r", *dateien,
                                             timeout=900)
                self.melden(("Installiert." if "Success" in out else f"Fehler: {out}"),
                            "gut" if "Success" in out else "fehler")
                return
            for d in dateien:
                self.melden(f"Installiere {Path(d).name} ...")
                rc, out = self.handy.adb_cmd("install", "-r", d, timeout=900)
                self.melden(f"{Path(d).name}: " + ("installiert." if "Success" in out
                                                   else f"Fehler: {out}"),
                            "gut" if "Success" in out else "fehler")
        self._hg(ablauf)

    # ======================================================================
    # Dateien
    # ======================================================================
    def datei_gehe(self, pfad: str) -> None:
        pfad = "/" + pfad.strip().strip("/")

        def ablauf():
            try:
                eintraege = self.handy.ls(pfad)
            except RuntimeError as fehler:
                self.melden(f"Fehler: {pfad}: {fehler}")
                return
            self.meldungen.put(("dateien", (pfad, eintraege)))
        self._hg(ablauf)

    def _dateien_anzeigen(self, pfad: str, eintraege: list[dict]) -> None:
        self.datei_pfad = pfad
        self.var_pfad.set(pfad)
        self.datei_liste.delete(*self.datei_liste.get_children())
        for e in eintraege:
            self.datei_liste.insert(
                "", "end", text=("▸ " if e["ordner"] else "   ") + e["name"],
                values=("" if e["ordner"] else groesse_text(e["groesse"]), e["datum"]),
                tags=("ordner" if e["ordner"] else "datei",))
        self.datei_eintraege = {iid: e for iid, e in
                                zip(self.datei_liste.get_children(), eintraege)}

    def _auswahl(self) -> list[dict]:
        return [self.datei_eintraege[i] for i in self.datei_liste.selection()
                if i in getattr(self, "datei_eintraege", {})]

    def _voll(self, name: str) -> str:
        return self.datei_pfad.rstrip("/") + "/" + name

    def datei_hoch(self) -> None:
        if self.datei_pfad not in ("/", ""):
            self.datei_gehe(str(Path(self.datei_pfad).parent))

    def _datei_doppelklick(self, _ereignis) -> None:
        auswahl = self._auswahl()
        if not auswahl:
            return
        if auswahl[0]["ordner"]:
            self.datei_gehe(self._voll(auswahl[0]["name"]))
        else:
            self.datei_am_pc_oeffnen()

    def datei_holen(self) -> None:
        auswahl = self._auswahl()
        if not auswahl:
            self.melden("Bitte Dateien oder Ordner auswählen.")
            return
        ziel = filedialog.askdirectory(parent=self, title="Zielordner auf dem PC")
        if not ziel:
            return
        quellen = [self._voll(e["name"]) for e in auswahl]
        self._hg(lambda: self._holen(quellen, ziel))

    def _vorhandener_ordner(self, name: str) -> str | None:
        """Erster vorhandener Ordner aus SCHNELLZUGRIFF[name] (läuft im Hintergrund)."""
        pruefung = "; ".join(f"[ -d {shlex.quote(o)} ] && echo {shlex.quote(o)}"
                             for o in SCHNELLZUGRIFF[name])
        _, out = self.handy.shell(pruefung + "; true")
        return out.splitlines()[0].strip() if out.strip() else None

    def _kein_ordner(self, name: str) -> None:
        self.melden(f"Fehler: Keinen Ordner für {name} gefunden. Gesucht in: " +
                    ", ".join(SCHNELLZUGRIFF[name]) +
                    (". Ist WhatsApp installiert und wurden schon Medien empfangen?"
                     if name.startswith("WhatsApp") else "."))

    def schnellzugriff(self, name: str) -> None:
        def ablauf():
            pfad = self._vorhandener_ordner(name)
            if pfad:
                self.datei_gehe(pfad)
            else:
                self._kein_ordner(name)
        self._hg(ablauf)

    def _ordner_holen_dialog(self, name: str) -> None:
        ziel = filedialog.askdirectory(parent=self, title=f"Zielordner für {name}")
        if not ziel:
            return

        def ablauf():
            quelle = self._vorhandener_ordner(name)
            if quelle:
                self._holen([quelle], ziel)
            else:
                self._kein_ordner(name)
        self._hg(ablauf)

    def _holen(self, quellen: list[str], ziel: str) -> None:
        for q in quellen:
            self.melden(f"Kopiere {q} ...")
            rc, out = self.handy.adb_cmd("pull", "-a", q, ziel, timeout=6 * 3600)
            letzte = out.splitlines()[-1] if out else ""
            self.melden(("Fertig: " if rc == 0 else "Fehler: ") + letzte,
                        "gut" if rc == 0 else "fehler")

    def datei_am_pc_oeffnen(self) -> None:
        auswahl = [e for e in self._auswahl() if not e["ordner"]]
        if not auswahl:
            return

        def ablauf():
            ordner = Path(tempfile.gettempdir()) / "handy-steuerung"
            ordner.mkdir(exist_ok=True)
            for e in auswahl:
                lokal = ordner / e["name"]
                rc, out = self.handy.adb_cmd("pull", self._voll(e["name"]), str(lokal),
                                             timeout=3600)
                if rc == 0:
                    subprocess.Popen(["xdg-open", str(lokal)], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                else:
                    self.melden(f"Fehler: {out}")
        self._hg(ablauf)

    def dateien_senden(self, zielordner: str) -> None:
        dateien = filedialog.askopenfilenames(parent=self,
                                              title=f"Dateien nach {zielordner} senden")
        if dateien:
            self._hg(lambda: self._senden(list(dateien), zielordner))

    def _senden(self, pfade: list[str], zielordner: str) -> None:
        ziel = zielordner.rstrip("/") + "/"
        for d in pfade:
            self.melden(f"Sende {Path(d).name} ...")
            rc, out = self.handy.adb_cmd("push", d, ziel, timeout=6 * 3600)
            self.melden(("Gesendet: " if rc == 0 else "Fehler: ") + Path(d).name,
                        "gut" if rc == 0 else "fehler")
            if rc == 0 and os.path.isfile(d):
                # Medienscanner anstoßen, damit Bilder sofort in der Galerie erscheinen
                uri = shlex.quote("file://" + ziel + Path(d).name)
                self.handy.shell("am broadcast -a android.intent.action."
                                 f"MEDIA_SCANNER_SCAN_FILE -d {uri} >/dev/null")
        if zielordner.rstrip("/") == self.datei_pfad.rstrip("/"):
            self.datei_gehe(zielordner)

    def _pc_zwischenablage_dateien(self) -> list[str]:
        """Liest im Dateimanager kopierte Dateien aus der PC-Zwischenablage."""
        for typ in ("x-special/gnome-copied-files", "text/uri-list", "UTF8_STRING",
                    "STRING"):
            try:
                inhalt = self.clipboard_get(type=typ)
            except tk.TclError:
                continue
            pfade = []
            for zeile in inhalt.splitlines():
                zeile = zeile.strip()
                if zeile.startswith("file://"):
                    zeile = unquote(urlparse(zeile).path)
                if zeile.startswith("/") and os.path.exists(zeile):
                    pfade.append(zeile)
            if pfade:
                return pfade
        return []

    def _dateien_einfuegen(self, _ereignis=None):
        pfade = self._pc_zwischenablage_dateien()
        if not pfade:
            self.melden("In der Zwischenablage liegen keine Dateien. Im Dateimanager Dateien "
                        "kopieren (Strg+C) und hier Strg+V drücken.")
            return "break"
        namen = "\n".join(Path(p).name for p in pfade[:15])
        mehr = f"\n... und {len(pfade) - 15} weitere" if len(pfade) > 15 else ""
        if self._ja(f"{len(pfade)} Einträge vom PC nach {self.datei_pfad} kopieren?"
                    f"\n\n{namen}{mehr}"):
            ziel = self.datei_pfad
            self._hg(lambda: self._senden(pfade, ziel))
        return "break"

    def datei_neuer_ordner(self) -> None:
        name = self._text_abfragen("Neuer Ordner", "Name des Ordners:", mehrzeilig=False)
        if name and "/" not in name:
            pfad = self._voll(name)

            def ablauf():
                rc, out = self.handy.shell(f"mkdir -p {shlex.quote(pfad)}")
                self.melden(f"Ordner angelegt: {pfad}" if rc == 0 else f"Fehler: {out}",
                            "gut" if rc == 0 else "fehler")
                self.datei_gehe(self.datei_pfad)
            self._hg(ablauf)

    def datei_umbenennen(self) -> None:
        auswahl = self._auswahl()
        if len(auswahl) != 1:
            self.melden("Bitte genau einen Eintrag auswählen.")
            return
        alt = auswahl[0]["name"]
        neu = self._text_abfragen("Umbenennen", "Neuer Name:", alt, mehrzeilig=False)
        if neu and neu != alt and "/" not in neu:
            def ablauf():
                rc, out = self.handy.shell(f"mv -n {shlex.quote(self._voll(alt))} "
                                           f"{shlex.quote(self._voll(neu))}")
                self.melden(f"Umbenannt in {neu}." if rc == 0 else f"Fehler: {out}",
                            "gut" if rc == 0 else "fehler")
                self.datei_gehe(self.datei_pfad)
            self._hg(ablauf)

    def datei_loeschen(self) -> None:
        auswahl = self._auswahl()
        if not auswahl:
            return
        namen = "\n".join(("[Ordner] " if e["ordner"] else "") + e["name"]
                          for e in auswahl[:15])
        mehr = f"\n... und {len(auswahl) - 15} weitere" if len(auswahl) > 15 else ""
        if not self._ja(f"Diese {len(auswahl)} Einträge endgültig auf dem Handy "
                        f"löschen?\n\n{namen}{mehr}"):
            return
        pfade = " ".join(shlex.quote(self._voll(e["name"])) for e in auswahl)

        def ablauf():
            rc, out = self.handy.shell(f"rm -rf -- {pfade}", timeout=600)
            self.melden(f"{len(auswahl)} Einträge gelöscht." if rc == 0
                        else f"Fehler: {out}", "gut" if rc == 0 else "fehler")
            self.datei_gehe(self.datei_pfad)
        self._hg(ablauf)

    # ======================================================================

    # ======================================================================
    # Reiter: Erweitert
    # ======================================================================
    def _reiter_erweitert(self, s) -> None:
        for c in range(3):
            s.columnconfigure(c, weight=1, uniform="ew")
        a = lambda befehl, ok: (lambda: self._adb_aktion(befehl, ok))
        self._knopfgruppe(s, "Anzeige (Entwickler)", [
            ("Animationen aus", lambda: self._animationen(0)),
            ("Animationen schnell", lambda: self._animationen(0.5)),
            ("Animationen normal", lambda: self._animationen(1)),
            ("Schriftgröße ...", self.schriftgroesse),
            ("Berührungen zeigen an", a("settings put system show_touches 1",
                                        "Berührungen werden angezeigt.")),
            ("Berührungen zeigen aus", a("settings put system show_touches 0",
                                         "Berührungen ausgeblendet.")),
            ("Zeigerposition an", a("settings put system pointer_location 1",
                                    "Zeigerposition an.")),
            ("Zeigerposition aus", a("settings put system pointer_location 0",
                                     "Zeigerposition aus.")),
            ("Auflösung/Dichte ändern ...", self.aufloesung_aendern),
            ("Auflösung/Dichte zurücksetzen", a("wm size reset; wm density reset",
                                                "Auflösung und Dichte zurückgesetzt.")),
        ], spalten=2, zeile=0, spalte=0)
        self._knopfgruppe(s, "Energie", [
            ("Termux von Akku-Optimierung ausnehmen", a(
                f"dumpsys deviceidle whitelist +{TERMUX_PAKET}; "
                f"dumpsys deviceidle whitelist +{TERMUX_API}",
                "Termux und Termux:API sind von der Akku-Optimierung ausgenommen.")),
            ("Ausnahmen anzeigen", lambda: self._adb_anzeigen(
                "Akku-Optimierung", "dumpsys deviceidle whitelist")),
            ("Tiefschlaf (Doze) erzwingen", a(
                "dumpsys battery unplug; dumpsys deviceidle force-idle",
                "Tiefschlaf erzwungen. Mit „Tiefschlaf beenden“ zurück.")),
            ("Tiefschlaf beenden", a("dumpsys deviceidle unforce; dumpsys battery reset",
                                     "Tiefschlaf beendet.")),
            ("Wakelocks anzeigen", lambda: self._adb_anzeigen(
                "Wakelocks", "dumpsys power | grep -iE 'wake_lock|PARTIAL_WAKE'")),
            ("Temperaturen", lambda: self._adb_anzeigen(
                "Temperaturen", "dumpsys thermalservice | head -60")),
            ("Akkustatistik zurücksetzen", self.akkustatistik_reset, "Gefahr.TButton"),
        ], zeile=0, spalte=1)
        self._knopfgruppe(s, "Netzwerk", [
            ("Privates DNS setzen ...", self.privates_dns),
            ("Privates DNS automatisch", a("settings put global private_dns_mode opportunistic",
                                           "Privates DNS: automatisch.")),
            ("Privates DNS aus", a("settings put global private_dns_mode off",
                                   "Privates DNS aus.")),
            ("Datensparmodus an", a("cmd netpolicy set restrict-background true",
                                    "Datensparmodus an.")),
            ("Datensparmodus aus", a("cmd netpolicy set restrict-background false",
                                     "Datensparmodus aus.")),
            ("Gespeicherte WLANs", lambda: self._adb_anzeigen(
                "Gespeicherte WLANs", "cmd wifi list-networks")),
            ("PC-Port am Handy freigeben ...", self.port_reverse),
            ("Weiterleitungen anzeigen", self.weiterleitungen_anzeigen),
        ], zeile=0, spalte=2)
        self._knopfgruppe(s, "Einstellungen und Aktivitäten", [
            ("Einstellungs-Editor ...", self.einstellungs_editor),
            ("Einstellungsseite öffnen ...", self.einstellungsseite),
            ("Aktivität starten ...", self.aktivitaet_starten),
            ("Broadcast senden ...", self.broadcast_senden),
            ("Aktuelle App und Aktivität", lambda: self._adb_anzeigen(
                "Vordergrund", "dumpsys activity activities 2>/dev/null | grep -E "
                "'topResumedActivity|mResumedActivity|mFocusedApp' | head -5")),
        ], zeile=1, spalte=0)
        self._knopfgruppe(s, "Diagnose", [
            ("Größte Dateien im Speicher", lambda: self._adb_anzeigen(
                "Größte Dateien (KB)", "du -a /sdcard/ 2>/dev/null | sort -rn | head -40",
                timeout=300)),
            ("Arbeitsspeicher je App", lambda: self._adb_anzeigen(
                "Arbeitsspeicher", "dumpsys meminfo | sed -n "
                "'/Total PSS by process/,/Total PSS by OOM/p' | head -50", timeout=120)),
            ("Sensoren (System)", lambda: self._adb_anzeigen(
                "Sensoren", "dumpsys sensorservice | head -80")),
            ("Fehlerbericht erstellen ...", self.fehlerbericht),
        ], zeile=1, spalte=1)
        self._knopfgruppe(s, "Statusleiste", [
            ("Demo-Modus an", self.demo_an),
            ("Demo-Modus aus", lambda: self._adb_aktion(
                "am broadcast -a com.android.systemui.demo -e command exit",
                "Demo-Modus aus.")),
        ], zeile=1, spalte=2)

    # ---------- Reiter: ADB-Shell ----------
    def _reiter_shell(self, s) -> None:
        s.columnconfigure(0, weight=1)
        s.rowconfigure(2, weight=1)
        s.rowconfigure(4, weight=1)
        zeile = ttk.Frame(s)
        zeile.grid(row=0, column=0, sticky="ew")
        ttk.Label(zeile, text="Befehl").pack(side="left")
        self.var_shell = tk.StringVar()
        feld = ttk.Entry(zeile, textvariable=self.var_shell)
        feld.pack(side="left", fill="x", expand=True, padx=6)
        feld.bind("<Return>", lambda _e: self.shell_ausfuehren())
        feld.bind("<Up>", lambda _e: self._shell_verlauf(-1))
        feld.bind("<Down>", lambda _e: self._shell_verlauf(1))
        feld._tipp = ("Befehl für die ADB-Shell des Handys, zum Beispiel „pm list users“ "
                      "oder „dumpsys battery“. Pfeil hoch und runter blättern im Verlauf.")
        ttk.Button(zeile, text="Shell ausführen", style="Akzent.TButton",
                   command=self.shell_ausfuehren).pack(side="left")
        ttk.Button(zeile, text="Ausgabe leeren",
                   command=lambda: self.shell_ausgabe.delete("1.0", "end")).pack(
            side="left", padx=(6, 0))
        ttk.Label(s, text="Läuft direkt als ADB-Shell-Nutzer: mehr Rechte als Termux, aber "
                          "kein Root.", style="Leise.TLabel").grid(row=1, column=0,
                                                                   sticky="w", pady=4)
        self.shell_ausgabe = self._textfeld(s, hoehe=9)
        self.shell_ausgabe.grid(row=2, column=0, sticky="nsew")
        self.shell_ausgabe._tipp = "Ausgabe der Shell-Befehle. Markieren und Strg+C kopiert."

        leiste = ttk.Frame(s)
        leiste.grid(row=3, column=0, sticky="ew", pady=(10, 4))
        ttk.Label(leiste, text="Logcat live", style="Titel.TLabel").pack(side="left")
        ttk.Label(leiste, text="Filter").pack(side="left", padx=(16, 4))
        self.var_logfilter = tk.StringVar()
        self.var_logfilter.trace_add(
            "write", lambda *_: setattr(self, "logfilter",
                                        self.var_logfilter.get().strip().lower()))
        filter_feld = ttk.Entry(leiste, textvariable=self.var_logfilter, width=24)
        filter_feld.pack(side="left")
        filter_feld._tipp = ("Nur Zeilen zeigen, die diesen Text enthalten (zum Beispiel "
                             "einen Paketnamen). Wirkt sofort auch bei laufender Ausgabe.")
        ttk.Label(leiste, text="Stufe").pack(side="left", padx=(12, 4))
        self.var_logstufe = tk.StringVar(value="Alle")
        stufe = ttk.Combobox(leiste, textvariable=self.var_logstufe, state="readonly",
                             width=9, values=["Alle", "Info", "Warnung", "Fehler"])
        stufe.pack(side="left")
        stufe._tipp = "Mindest-Wichtigkeit der Meldungen. Gilt ab dem nächsten Start."
        self.knopf_logcat = ttk.Button(leiste, text="Logcat starten",
                                       command=self.logcat_umschalten)
        self.knopf_logcat.pack(side="left", padx=(12, 0))
        ttk.Button(leiste, text="Logcat leeren",
                   command=lambda: self.logcat_ausgabe.delete("1.0", "end")).pack(
            side="left", padx=6)
        ttk.Button(leiste, text="Logcat sichern ...",
                   command=self.logcat_sichern).pack(side="left")
        self.logcat_ausgabe = self._textfeld(s, hoehe=9)
        self.logcat_ausgabe.configure(wrap="none")
        self.logcat_ausgabe.grid(row=4, column=0, sticky="nsew")
        self.logcat_ausgabe.tag_configure("E", foreground=FARBE["fehler"])
        self.logcat_ausgabe.tag_configure("W", foreground=FARBE["warn"])
        self.logcat_ausgabe._tipp = "Laufende Systemmeldungen des Handys (höchstens 5000 Zeilen)."

    def _zeige_reiter(self, name: str) -> None:
        """Wechselt thread-sicher zum Reiter mit diesem Namen."""
        def wechseln():
            for tab in self.reiter.tabs():
                if self.reiter.tab(tab, "text") == name:
                    self.reiter.select(tab)
        self.meldungen.put(("aufruf", wechseln))

    # ---------- ADB-Shell ----------
    def shell_ausfuehren(self) -> None:
        befehl = self.var_shell.get().strip()
        if not befehl:
            return
        if not self.shell_verlauf or self.shell_verlauf[-1] != befehl:
            self.shell_verlauf.append(befehl)
        self.shell_pos = len(self.shell_verlauf)
        self.var_shell.set("")

        def ablauf():
            self.meldungen.put(("shell", f"$ {befehl}"))
            rc, out = self.handy.shell(befehl, timeout=300)
            self.meldungen.put(("shell", (out or "(keine Ausgabe)") +
                                ("" if rc == 0 else f"\n[Code {rc}]")))
        self._hg(ablauf)

    def _shell_verlauf(self, schritt: int) -> str:
        if self.shell_verlauf:
            self.shell_pos = max(0, min(len(self.shell_verlauf), self.shell_pos + schritt))
            self.var_shell.set(self.shell_verlauf[self.shell_pos]
                               if self.shell_pos < len(self.shell_verlauf) else "")
        return "break"

    def logcat_umschalten(self) -> None:
        if self.logcat_proz and self.logcat_proz.poll() is None:
            self.logcat_proz.terminate()
            self.logcat_proz = None
            self.knopf_logcat.configure(text="Logcat starten")
            self.melden("Logcat gestoppt.")
            return
        if not self.handy.serial:
            self.melden("Fehler: Kein Handy verbunden.")
            return
        stufe = {"Alle": "V", "Info": "I", "Warnung": "W", "Fehler": "E"}[
            self.var_logstufe.get()]
        proz = subprocess.Popen(self.handy.adb_args() + ["logcat", "-v", "time", "-T", "300",
                                                         f"*:{stufe}"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", bufsize=1)
        self.logcat_proz = proz
        self.knopf_logcat.configure(text="Logcat stoppen")
        self.melden("Logcat läuft.")

        def lesen():
            puffer, letzte = [], time.time()
            for zeile in proz.stdout:
                if self.logfilter and self.logfilter not in zeile.lower():
                    continue
                puffer.append(zeile)
                if time.time() - letzte > 0.3 or len(puffer) > 300:
                    self.meldungen.put(("logcat", puffer))
                    puffer, letzte = [], time.time()
            if puffer:
                self.meldungen.put(("logcat", puffer))
        threading.Thread(target=lesen, daemon=True).start()

    def _logcat_anfuegen(self, zeilen: list[str]) -> None:
        feld = self.logcat_ausgabe
        unten = feld.yview()[1] > 0.98
        for z in zeilen:
            # Format "-v time": "11-30 20:01:02.123 E/Tag( 123): Text"
            teile = z.split(None, 3)
            stufe = teile[2][0] if len(teile) > 2 and teile[2][:1] in "EW" else ""
            feld.insert("end", z, stufe)
        anzahl = int(feld.index("end-1c").split(".")[0])
        if anzahl > 5000:
            feld.delete("1.0", f"{anzahl - 5000}.0")
        if unten:
            feld.see("end")

    def logcat_sichern(self) -> None:
        ziel = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                            initialfile=f"logcat_{zeitstempel()}.txt")
        if ziel:
            Path(ziel).write_text(self.logcat_ausgabe.get("1.0", "end"), encoding="utf-8")
            self.melden(f"Logcat gespeichert: {ziel}", "gut")

    # ---------- Steuerung: gezielt ----------
    def koordinate(self, lang: bool) -> None:
        b, h = self.handy.bildschirm_groesse() if self.handy.serial else (1080, 2340)
        eingabe = self._text_abfragen(
            "Lange drücken" if lang else "Tippen",
            f"Position als „x y“ in Pixeln (Bildschirm {b}x{h}).\n"
            "Tipp: Im Reiter Erweitert „Zeigerposition an“ zeigt die Koordinaten am Handy.",
            f"{b // 2} {h // 2}", mehrzeilig=False)
        if not eingabe:
            return
        try:
            x, y = (int(float(v)) for v in eingabe.replace(",", " ").split()[:2])
        except ValueError:
            self.melden("Fehler: Bitte zwei Zahlen eingeben, zum Beispiel „540 1200“.")
            return
        befehl = (f"input swipe {x} {y} {x} {y} 900" if lang else f"input tap {x} {y}")
        self._adb_aktion(befehl, f"{'Lange gedrückt' if lang else 'Getippt'} bei {x}, {y}.")

    def entsperren(self) -> None:
        def ablauf():
            self.handy.wecken()
            time.sleep(0.5)
            self.handy.wischen("hoch")
            time.sleep(1)
            if self.handy.gesperrt():
                self.melden("Das Handy ist mit PIN, Muster oder Fingerabdruck gesichert. "
                            "Bitte am Handy entsperren.", "fehler")
            else:
                self.melden("Entsperrt.", "gut")
        self._hg(ablauf)

    # ---------- Apps: tiefer ----------
    def _app_befehl(self, befehl: str, ok_text: str) -> None:
        def ablauf():
            rc, out = self.handy.shell(befehl, timeout=60)
            if rc == 0 and not re.search(r"Error|Exception|Failure", out):
                self.melden(ok_text + (f" ({out})" if out else ""), "gut")
                self.apps_laden()
            else:
                self.melden(f"Fehler: {out or rc}")
        self._hg(ablauf)

    def app_wiederherstellen(self) -> None:
        auswahl = self.app_liste.selection()
        paket = self._text_abfragen(
            "App wiederherstellen", "Paketname der für den Nutzer entfernten App:",
            auswahl[0] if auswahl else "", mehrzeilig=False)
        if paket:
            self._app_befehl(f"cmd package install-existing {shlex.quote(paket)}",
                             f"{paket} wiederhergestellt.")

    def _rechte_lesen(self, paket: str) -> list[tuple[str, bool]]:
        """Liest die Laufzeit-Berechtigungen einer App für Nutzer 0."""
        _, out = self.handy.shell(f"dumpsys package {shlex.quote(paket)}", timeout=30)
        rechte, im_nutzer, im_block = [], False, False
        for zeile in out.splitlines():
            s = zeile.strip()
            if re.match(r"User \d+:", s):
                # dumpsys listet mehrere Blöcke je Nutzer, nur Nutzer 0 zählt
                im_nutzer, im_block = s.startswith("User 0:"), False
                continue
            if im_nutzer and s == "runtime permissions:":
                im_block = True
                continue
            if im_block:
                m = re.match(r"([\w.]+): granted=(true|false)", s)
                if m:
                    rechte.append((m.group(1), m.group(2) == "true"))
                elif s:
                    im_block = False
        return rechte

    def _rechte_dialog_laden(self, paket: str) -> None:
        rechte = self._rechte_lesen(paket)
        self.meldungen.put(("aufruf", lambda: self._rechte_dialog(paket, rechte)))

    def _rechte_dialog(self, paket: str, rechte: list[tuple[str, bool]]) -> None:
        fenster = self._dialog(f"Berechtigungen: {paket}")
        fenster.geometry(self._groesse(820, 620))
        rahmen = ttk.Frame(fenster, padding=10)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text="Doppelklick schaltet um. Nur Laufzeit-Berechtigungen, "
                               "die Android per ADB ändern lässt.",
                  style="Leise.TLabel").pack(anchor="w", pady=(0, 6))
        baum = ttk.Treeview(rahmen, columns=("recht", "status"), show="headings",
                            selectmode="extended")
        baum.heading("recht", text="Berechtigung")
        baum.heading("status", text="Status")
        f = max(1.0, self.winfo_fpixels("1i") / 96)
        baum.column("recht", width=int(560 * f))
        baum.column("status", width=int(140 * f))
        baum.tag_configure("an", foreground=FARBE["gut"])
        baum.tag_configure("aus", foreground=FARBE["text2"])
        baum.pack(fill="both", expand=True)

        def fuellen(liste):
            if not baum.winfo_exists():
                return
            baum.delete(*baum.get_children())
            for name, an in liste:
                baum.insert("", "end", iid=name, values=(
                    name.replace("android.permission.", ""),
                    "erteilt" if an else "nicht erteilt"), tags=("an" if an else "aus",))
            if not liste:
                baum.insert("", "end", values=("(keine Laufzeit-Berechtigungen)", ""))
        fuellen(rechte)

        def aendern(erteilen: bool | None):
            auswahl = [i for i in baum.selection() if i.count(".")]
            if not auswahl:
                return
            stand = dict(rechte_jetzt[0])

            def ablauf():
                for r in auswahl:
                    an = (not stand.get(r, False)) if erteilen is None else erteilen
                    rc, out = self.handy.shell(
                        f"pm {'grant' if an else 'revoke'} {shlex.quote(paket)} {r}")
                    kurz = r.split(".")[-1]
                    if rc == 0:
                        self.melden(f"{kurz} {'erteilt' if an else 'entzogen'}.", "gut")
                    else:
                        self.melden(f"Fehler bei {kurz}: {out}")
                neu = self._rechte_lesen(paket)
                rechte_jetzt[0] = neu
                self.meldungen.put(("aufruf", lambda: fuellen(neu)))
            self._hg(ablauf)
        rechte_jetzt = [rechte]
        baum.bind("<Double-1>", lambda _e: aendern(None))
        leiste = ttk.Frame(rahmen)
        leiste.pack(fill="x", pady=(8, 0))
        ttk.Button(leiste, text="Schließen", command=fenster.destroy).pack(side="right")
        ttk.Button(leiste, text="Entziehen", style="Gefahr.TButton",
                   command=lambda: aendern(False)).pack(side="right", padx=6)
        ttk.Button(leiste, text="Erteilen", command=lambda: aendern(True)).pack(side="right")

    # ---------- Erweitert: Anzeige und Energie ----------
    def _animationen(self, faktor: float) -> None:
        befehl = "; ".join(f"settings put global {n} {faktor}" for n in (
            "window_animation_scale", "transition_animation_scale",
            "animator_duration_scale"))
        self._adb_aktion(befehl, f"Animationen auf {faktor}x gesetzt.")

    def schriftgroesse(self) -> None:
        aktuell = self.handy.shell("settings get system font_scale")[1].strip() or "1.0"
        wert = self._text_abfragen("Schriftgröße", "Faktor von 0.8 bis 2.0 (1.0 = normal):",
                                   aktuell, mehrzeilig=False)
        if not wert:
            return
        try:
            zahl = float(wert.replace(",", "."))
        except ValueError:
            zahl = 0
        if not 0.5 <= zahl <= 2.5:
            self.melden("Fehler: Bitte eine Zahl zwischen 0.8 und 2.0 eingeben.")
            return
        self._adb_aktion(f"settings put system font_scale {zahl}",
                         f"Schriftgröße auf {zahl} gesetzt.")

    def aufloesung_aendern(self) -> None:
        groesse = self.handy.shell("wm size")[1]
        dichte = self.handy.shell("wm density")[1]
        eingabe = self._text_abfragen(
            "Auflösung und Dichte",
            f"Aktuell:\n{groesse}\n{dichte}\n\nNeue Werte als „BREITExHÖHE DICHTE“, zum "
            "Beispiel „1080x2340 420“. Nur die Dichte: „- 420“.\nZurück geht es jederzeit "
            "mit „Auflösung/Dichte zurücksetzen“.", mehrzeilig=False)
        if not eingabe:
            return
        teile = eingabe.split()
        befehle = []
        if teile and re.fullmatch(r"\d{3,4}x\d{3,4}", teile[0]):
            befehle.append(f"wm size {teile[0]}")
        if len(teile) > 1 and teile[1].isdigit() and 120 <= int(teile[1]) <= 800:
            befehle.append(f"wm density {teile[1]}")
        if not befehle:
            self.melden("Fehler: Eingabe nicht verstanden, zum Beispiel „1080x2340 420“.")
            return
        if self._ja("Anzeige ändern?\n\n" + "\n".join(befehle)):
            self._adb_aktion("; ".join(befehle), "Anzeige geändert.")

    def akkustatistik_reset(self) -> None:
        if self._ja("Die Akku-Verbrauchsstatistik des Handys zurücksetzen?\n\nDie "
                    "bisherige Verbrauchsübersicht je App geht dabei verloren."):
            self._adb_aktion("dumpsys batterystats --reset", "Akkustatistik zurückgesetzt.")

    # ---------- Erweitert: Netzwerk ----------
    def privates_dns(self) -> None:
        aktuell = self.handy.shell("settings get global private_dns_specifier")[1].strip()
        name = self._text_abfragen(
            "Privates DNS", "Hostname des DNS-Anbieters (DNS über TLS), zum Beispiel "
            "one.one.one.one:", "" if aktuell == "null" else aktuell, mehrzeilig=False)
        if name and re.fullmatch(r"[A-Za-z0-9.-]+", name):
            self._adb_aktion(f"settings put global private_dns_specifier {name}; "
                             "settings put global private_dns_mode hostname",
                             f"Privates DNS: {name}.")
        elif name:
            self.melden("Fehler: Ungültiger Hostname.")

    def port_reverse(self) -> None:
        port = self._text_abfragen(
            "PC-Port freigeben", "Port eines Dienstes auf dem PC, der am Handy unter "
            "localhost erreichbar sein soll (zum Beispiel 8000 für einen Testserver):",
            mehrzeilig=False)
        if port and port.isdigit() and 0 < int(port) < 65536:
            def ablauf():
                rc, out = self.handy.adb_cmd("reverse", f"tcp:{port}", f"tcp:{port}")
                self.melden(f"Am Handy ist jetzt localhost:{port} der PC-Port {port}."
                            if rc == 0 else f"Fehler: {out}", "gut" if rc == 0 else "fehler")
            self._hg(ablauf)
        elif port:
            self.melden("Fehler: Bitte eine Portnummer eingeben.")

    def weiterleitungen_anzeigen(self) -> None:
        def ablauf():
            _, vor = self.handy.adb_cmd("forward", "--list")
            _, rueck = self.handy.adb_cmd("reverse", "--list")
            self.zeigen("Weiterleitungen",
                        "PC -> Handy (forward):\n" + (vor or "(keine)") +
                        "\n\nHandy -> PC (reverse):\n" + (rueck or "(keine)"))
        self._hg(ablauf)

    # ---------- Erweitert: Einstellungen und Aktivitäten ----------
    def _auswahl_abfragen(self, titel: str, frage: str, optionen: list[str]) -> str | None:
        fenster = self._dialog(titel)
        rahmen = ttk.Frame(fenster, padding=12)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text=frage).pack(anchor="w", pady=(0, 6))
        liste = tk.Listbox(rahmen, height=min(18, len(optionen)), width=45,
                           bg=FARBE["bg2"], fg=FARBE["text"], relief="flat",
                           highlightthickness=1, highlightbackground=FARBE["rand"],
                           selectbackground=FARBE["akzent"], activestyle="none")
        for o in optionen:
            liste.insert("end", o)
        liste.pack(fill="both", expand=True)
        ergebnis: list[str | None] = [None]

        def ok(_e=None):
            if liste.curselection():
                ergebnis[0] = liste.get(liste.curselection()[0])
            fenster.destroy()
        liste.bind("<Double-1>", ok)
        liste.bind("<Return>", ok)
        knoepfe = ttk.Frame(rahmen)
        knoepfe.pack(fill="x", pady=(10, 0))
        ttk.Button(knoepfe, text="Öffnen", style="Akzent.TButton", command=ok).pack(
            side="right")
        ttk.Button(knoepfe, text="Abbrechen", command=fenster.destroy).pack(
            side="right", padx=6)
        fenster.bind("<Escape>", lambda _e: fenster.destroy())
        liste.focus_set()
        fenster.grab_set()
        self.wait_window(fenster)
        return ergebnis[0]

    EINSTELLUNGSSEITEN = {
        "WLAN": "android.settings.WIFI_SETTINGS",
        "Bluetooth": "android.settings.BLUETOOTH_SETTINGS",
        "Mobilfunk": "android.settings.NETWORK_OPERATOR_SETTINGS",
        "Datennutzung": "android.settings.DATA_USAGE_SETTINGS",
        "Anzeige": "android.settings.DISPLAY_SETTINGS",
        "Ton": "android.settings.SOUND_SETTINGS",
        "Akku": "android.intent.action.POWER_USAGE_SUMMARY",
        "Energiesparmodus": "android.settings.BATTERY_SAVER_SETTINGS",
        "Apps": "android.settings.APPLICATION_SETTINGS",
        "Standard-Apps": "android.settings.MANAGE_DEFAULT_APPS_SETTINGS",
        "Benachrichtigungszugriff": "android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS",
        "Bedienungshilfen": "android.settings.ACCESSIBILITY_SETTINGS",
        "Standort": "android.settings.LOCATION_SOURCE_SETTINGS",
        "Sicherheit": "android.settings.SECURITY_SETTINGS",
        "Datenschutz": "android.settings.PRIVACY_SETTINGS",
        "Speicher": "android.settings.INTERNAL_STORAGE_SETTINGS",
        "Datum und Uhrzeit": "android.settings.DATE_SETTINGS",
        "Sprache": "android.settings.LOCALE_SETTINGS",
        "Tastatur": "android.settings.INPUT_METHOD_SETTINGS",
        "NFC": "android.settings.NFC_SETTINGS",
        "Hotspot und Tethering": "android.settings.TETHER_SETTINGS",
        "VPN": "android.settings.VPN_SETTINGS",
        "Entwickleroptionen": "android.settings.APPLICATION_DEVELOPMENT_SETTINGS",
        "Geräteinfo": "android.settings.DEVICE_INFO_SETTINGS",
        "Über anderen Apps einblenden": "android.settings.action.MANAGE_OVERLAY_PERMISSION",
        "Nutzungsdatenzugriff": "android.settings.USAGE_ACCESS_SETTINGS",
    }

    def einstellungsseite(self) -> None:
        name = self._auswahl_abfragen("Einstellungsseite öffnen",
                                      "Welche Seite soll sich am Handy öffnen?",
                                      list(self.EINSTELLUNGSSEITEN))
        if name:
            self._adb_aktion(f"am start -a {self.EINSTELLUNGSSEITEN[name]}",
                             f"Einstellungen „{name}“ geöffnet.")

    def aktivitaet_starten(self) -> None:
        ziel = self._text_abfragen(
            "Aktivität starten", "Komponente als Paket/Aktivität, zum Beispiel "
            "com.android.settings/.Settings:", mehrzeilig=False)
        if ziel and re.fullmatch(r"[\w.]+/[\w.$]+", ziel):
            self._adb_aktion(f"am start -n {shlex.quote(ziel)}", f"{ziel} gestartet.")
        elif ziel:
            self.melden("Fehler: Format Paket/Aktivität, zum Beispiel "
                        "com.android.settings/.Settings.")

    def broadcast_senden(self) -> None:
        aktion = self._text_abfragen(
            "Broadcast senden", "Intent-Aktion, zum Beispiel "
            "android.intent.action.MEDIA_SCANNER_SCAN_FILE:", mehrzeilig=False)
        if aktion and re.fullmatch(r"[\w.]+", aktion):
            if self._ja(f"Broadcast „{aktion}“ an das System senden?"):
                self._adb_aktion(f"am broadcast -a {aktion}", f"Broadcast {aktion} gesendet.")
        elif aktion:
            self.melden("Fehler: Ungültige Aktion.")

    def einstellungs_editor(self) -> None:
        fenster = self._dialog("Einstellungs-Editor")
        fenster.geometry(self._groesse(1000, 700))
        rahmen = ttk.Frame(fenster, padding=10)
        rahmen.pack(fill="both", expand=True)
        leiste = ttk.Frame(rahmen)
        leiste.pack(fill="x", pady=(0, 6))
        ttk.Label(leiste, text="Bereich").pack(side="left")
        bereich = tk.StringVar(value="system")
        auswahl = ttk.Combobox(leiste, textvariable=bereich, state="readonly", width=10,
                               values=["system", "secure", "global"])
        auswahl.pack(side="left", padx=6)
        ttk.Label(leiste, text="Suche").pack(side="left", padx=(12, 4))
        suche = tk.StringVar()
        ttk.Entry(leiste, textvariable=suche, width=30).pack(side="left")
        anzahl = ttk.Label(leiste, text="", style="Leise.TLabel")
        anzahl.pack(side="left", padx=10)
        ttk.Label(rahmen, text="Vorsicht: Falsche Werte können das Handy stören. Jede "
                               "Änderung fragt vorher nach.",
                  style="Warn.TLabel").pack(anchor="w", pady=(0, 6))
        baum = ttk.Treeview(rahmen, columns=("name", "wert"), show="headings")
        baum.heading("name", text="Name")
        baum.heading("wert", text="Wert")
        f = max(1.0, self.winfo_fpixels("1i") / 96)
        baum.column("name", width=int(420 * f))
        baum.column("wert", width=int(480 * f))
        sb = ttk.Scrollbar(rahmen, orient="vertical", command=baum.yview)
        baum.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        baum.pack(fill="both", expand=True)
        daten: dict[str, str] = {}

        def zeigen():
            if not baum.winfo_exists():
                return
            baum.delete(*baum.get_children())
            f = suche.get().lower()
            treffer = [(k, v) for k, v in sorted(daten.items())
                       if f in k.lower() or f in v.lower()]
            for k, v in treffer:
                baum.insert("", "end", iid=k, values=(k, v))
            anzahl.configure(text=f"{len(treffer)} von {len(daten)}")

        def laden(*_):
            ns = bereich.get()

            def ablauf():
                _, out = self.handy.shell(f"settings list {ns}", timeout=30)
                neu = {}
                for z in out.splitlines():
                    if "=" in z:
                        k, v = z.split("=", 1)
                        neu[k] = v
                def setzen():
                    daten.clear()
                    daten.update(neu)
                    zeigen()
                self.meldungen.put(("aufruf", setzen))
            self._hg(ablauf)

        def bearbeiten(_e=None):
            if not baum.selection():
                return
            name = baum.selection()[0]
            neu = self._text_abfragen("Wert ändern", f"{bereich.get()} / {name}:",
                                      daten.get(name, ""), mehrzeilig=False)
            if neu is None or neu == daten.get(name):
                return
            if self._ja(f"{bereich.get()} / {name}\n\nalt: {daten.get(name)}\nneu: {neu}"
                        "\n\nÜbernehmen?"):
                ns = bereich.get()

                def ablauf():
                    rc, out = self.handy.shell(
                        f"settings put {ns} {shlex.quote(name)} {shlex.quote(neu)}")
                    self.melden(f"{name} = {neu}" if rc == 0 else f"Fehler: {out}",
                                "gut" if rc == 0 else "fehler")
                    self.meldungen.put(("aufruf", laden))
                self._hg(ablauf)

        def kopieren(_e=None):
            zeilen = [f"{k}={daten.get(k, '')}" for k in baum.selection()]
            if zeilen:
                self._in_ablage("\n".join(zeilen), f"{len(zeilen)} Einstellungen kopiert.")
            return "break"
        auswahl.bind("<<ComboboxSelected>>", laden)
        suche.trace_add("write", lambda *_: zeigen())
        baum.bind("<Double-1>", bearbeiten)
        baum.bind("<Control-c>", kopieren)
        unten = ttk.Frame(rahmen)
        unten.pack(fill="x", pady=(8, 0))
        ttk.Button(unten, text="Schließen", command=fenster.destroy).pack(side="right")
        ttk.Button(unten, text="Wert ändern ...", command=bearbeiten).pack(side="right",
                                                                           padx=6)
        ttk.Button(unten, text="Kopieren", command=kopieren).pack(side="right")
        ttk.Button(unten, text="Neu laden", command=laden).pack(side="left")
        laden()

    # ---------- Erweitert: Diagnose und Statusleiste ----------
    def fehlerbericht(self) -> None:
        ziel = filedialog.asksaveasfilename(parent=self, defaultextension=".zip",
                                            initialfile=f"fehlerbericht_{zeitstempel()}.zip")
        if not ziel:
            return
        self.melden("Erstelle Fehlerbericht. Das dauert einige Minuten ...")

        def ablauf():
            rc, out = self.handy.adb_cmd("bugreport", ziel, timeout=1800)
            self.melden(f"Fehlerbericht gespeichert: {ziel}" if rc == 0 else
                        f"Fehler: {out[-300:]}", "gut" if rc == 0 else "fehler")
        self._hg(ablauf)

    def demo_an(self) -> None:
        d = "am broadcast -a com.android.systemui.demo -e command"
        self._adb_aktion("; ".join([
            "settings put global sysui_demo_allowed 1",
            f"{d} enter",
            f"{d} clock -e hhmm 1200",
            f"{d} battery -e level 100 -e plugged false",
            f"{d} network -e wifi show -e level 4",
            f"{d} network -e mobile show -e datatype none -e level 4",
            f"{d} notifications -e visible false",
        ]), "Demo-Modus an: aufgeräumte Statusleiste für Screenshots. Manche Hersteller "
            "ignorieren ihn.")


    # ======================================================================
    # Automatisch verbinden und Einrichtungs-Assistent
    # ======================================================================
    def _auto_verbinden(self) -> bool:
        """Verbindet ohne Eintippen: Port weiterleiten, Termux starten, auf sshd warten."""
        h = self.handy
        if not SSH_SCHLUESSEL.exists():
            return False
        h.port_weiterleiten()
        if h.ssh_ok():
            return True
        if "package:" not in h.shell(f"pm path {TERMUX_PAKET}")[1]:
            return False
        self.melden("Starte Termux, um automatisch per SSH zu verbinden ...")
        h.termux_starten()
        for _ in range(8):
            time.sleep(1.5)
            if h.ssh_ok():
                self.melden("SSH zu Termux automatisch verbunden.", "gut")
                return True
        self.melden("Automatisch verbinden hat nicht geklappt. Die Einrichtung zeigt, "
                    "was fehlt.")
        return False

    def einrichtung_oeffnen(self) -> None:
        if self.assistent is not None and self.assistent.winfo_exists():
            self.assistent.deiconify()
            self.assistent.lift()
            self._einrichtung_pruefen()
            return
        f = self._dialog("Einrichtung prüfen")
        self.assistent = f
        self.e_daten, self.e_fest = [], False
        f.geometry(self._groesse(1150, 720))
        rahmen = ttk.Frame(f, padding=12)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text="Einrichtung von PC und Handy",
                  style="Titel.TLabel").pack(anchor="w")
        faktor = max(1.0, self.winfo_fpixels("1i") / 96)
        ttk.Label(rahmen, text="Die Liste prüft sich alle paar Sekunden selbst. Grün ist "
                               "erledigt, Rot muss erledigt werden, Gelb ist empfohlen. Ein "
                               "Klick auf einen Punkt zeigt die Anleitung.",
                  style="Leise.TLabel", wraplength=int(1080 * faktor)).pack(
            anchor="w", pady=(2, 8))
        inhalt = ttk.Frame(rahmen)
        inhalt.pack(fill="both", expand=True)
        inhalt.columnconfigure(1, weight=1)
        inhalt.rowconfigure(0, weight=1)
        self.e_liste = ttk.Treeview(inhalt, show="tree", selectmode="browse", height=14)
        self.e_liste.column("#0", width=int(370 * faktor))
        for tag, farbe in (("ok", FARBE["gut"]), ("fehler", FARBE["fehler"]),
                           ("warn", FARBE["warn"]), ("wartet", FARBE["text2"])):
            self.e_liste.tag_configure(tag, foreground=farbe)
        self.e_liste.grid(row=0, column=0, sticky="ns")
        self.e_liste.bind("<ButtonRelease-1>", lambda _e: self._einrichtung_klick())
        detail = ttk.Frame(inhalt, padding=(14, 0, 0, 0))
        detail.grid(row=0, column=1, sticky="nsew")
        self.e_titel = ttk.Label(detail, text="", style="Titel.TLabel")
        self.e_titel.pack(anchor="w")
        self.e_info = ttk.Label(detail, text="", wraplength=int(700 * faktor),
                                justify="left")
        self.e_info.pack(anchor="w", pady=(4, 8))
        self.e_text = self._textfeld(detail, hoehe=16)
        self.e_text.configure(font=("TkDefaultFont", 10), spacing1=2, padx=8, pady=6)
        self.e_text.pack(fill="both", expand=True)
        self.e_text.tag_configure("nr", foreground=FARBE["akzent2"],
                                  font=("TkDefaultFont", 10, "bold"))
        self.e_text.tag_configure("code", foreground=FARBE["gut"],
                                  font=("DejaVu Sans Mono", 10))
        self.e_text.bind("<1>", lambda _e: self.e_text.focus_set(), add="+")
        self.e_knoepfe = ttk.Frame(detail)
        self.e_knoepfe.pack(fill="x", pady=(8, 0))
        unten = ttk.Frame(rahmen)
        unten.pack(fill="x", pady=(10, 0))
        self.e_gesamt = ttk.Label(unten, text="Prüfe ...")
        self.e_gesamt.pack(side="left")
        ttk.Button(unten, text="Schließen", command=f.destroy).pack(side="right")
        ttk.Button(unten, text="Jetzt prüfen", style="Akzent.TButton",
                   command=self._einrichtung_pruefen).pack(side="right", padx=6)
        self._tipps_anmelden(f)
        self._einrichtung_pruefen()
        self.after(4000, self._einrichtung_schleife)

    def _einrichtung_schleife(self) -> None:
        if self.assistent is None or not self.assistent.winfo_exists():
            return
        if not self.verbinden_sperre.locked():
            self._einrichtung_pruefen()
        self.after(4000, self._einrichtung_schleife)

    def _einrichtung_pruefen(self) -> None:
        if self.e_laeuft:
            return
        self.e_laeuft = True

        def ablauf():
            try:
                daten = self._pruefungen()
                self.meldungen.put(("aufruf", lambda: self._einrichtung_zeigen(daten)))
            except Exception as fehler:
                self.melden(f"Fehler bei der Prüfung: {fehler}")
            finally:
                self.e_laeuft = False
        threading.Thread(target=ablauf, daemon=True).start()

    def _einrichtung_klick(self) -> None:
        self.e_fest = True
        self._einrichtung_detail(erzwingen=True)

    def _einrichtung_zeigen(self, daten: list[dict]) -> None:
        if self.assistent is None or not self.assistent.winfo_exists():
            return
        def kern(d):
            # Vergleich ohne die Knopf-Funktionen (die sind bei jeder Prüfung neu)
            return (d["status"], d["info"], tuple(d["schritte"]), d.get("befehl"),
                    tuple(a[0] for a in d.get("aktionen", [])))
        alt = {d["id"]: kern(d) for d in self.e_daten}
        self.e_daten = daten
        zeichen = {"ok": "✓", "fehler": "✗", "warn": "!", "wartet": "…"}
        auswahl = self.e_liste.selection()
        self.e_liste.delete(*self.e_liste.get_children())
        for d in daten:
            self.e_liste.insert("", "end", iid=d["id"], tags=(d["status"],),
                                text=f" {zeichen[d['status']]}  {d['titel']}")
        ziel = auswahl[0] if (self.e_fest and auswahl and
                              self.e_liste.exists(auswahl[0])) else None
        if ziel is None:
            offen = ([d for d in daten if d["status"] == "fehler"] or
                     [d for d in daten if d["status"] == "warn"] or daten)
            ziel = offen[0]["id"]
        self.e_liste.selection_set(ziel)
        self.e_liste.see(ziel)
        neu = next(d for d in daten if d["id"] == ziel)
        self._einrichtung_detail(erzwingen=alt.get(ziel) != kern(neu) or not auswahl
                                 or auswahl[0] != ziel)
        fehler = [d for d in daten if d["status"] == "fehler"]
        warn = [d for d in daten if d["status"] == "warn"]
        if fehler:
            self.e_gesamt.configure(text=f"{len(fehler)} Punkt(e) fehlen noch, "
                                         f"{len(warn)} empfohlen.", style="Fehler.TLabel")
        elif warn:
            self.e_gesamt.configure(text=f"Grundfunktionen bereit. {len(warn)} Punkt(e) "
                                         "für den vollen Umfang empfohlen.",
                                    style="Warn.TLabel")
        else:
            self.e_gesamt.configure(text="Alles bereit. Das Programm kann in vollem Umfang "
                                         "genutzt werden.", style="Gut.TLabel")

    def _einrichtung_detail(self, erzwingen: bool = False) -> None:
        if not erzwingen or not self.e_liste.selection():
            return
        kennung = self.e_liste.selection()[0]
        d = next((x for x in self.e_daten if x["id"] == kennung), None)
        if d is None:
            return
        self.e_titel.configure(text=d["titel"], style={
            "ok": "Gut.TLabel", "fehler": "Fehler.TLabel", "warn": "Warn.TLabel"}.get(
            d["status"], "Titel.TLabel"))
        self.e_info.configure(text=d["info"])
        feld = self.e_text
        feld.configure(state="normal")
        feld.delete("1.0", "end")
        nummer = 0
        schritte = d["schritte"]
        for i, schritt in enumerate(schritte):
            if schritt.startswith("  "):
                feld.insert("end", "      • " + schritt.strip() + "\n")
            else:
                nummer += 1
                feld.insert("end", f"{nummer}. ", "nr")
                feld.insert("end", schritt + "\n")
            # Leerzeile nur, wenn kein Unterpunkt folgt
            if i + 1 >= len(schritte) or not schritte[i + 1].startswith("  "):
                feld.insert("end", "\n")
        if d.get("befehl"):
            feld.insert("end", "Befehl:\n", "nr")
            feld.insert("end", d["befehl"] + "\n", "code")
        if not d["schritte"] and not d.get("befehl"):
            feld.insert("end", "Nichts zu tun." if d["status"] == "ok" else "")
        feld.configure(state="disabled")
        for kind in self.e_knoepfe.winfo_children():
            kind.destroy()
        aktionen = list(d.get("aktionen", []))
        if d.get("befehl"):
            befehl = d["befehl"]
            aktionen.append(("Befehl kopieren",
                             lambda: self._in_ablage(befehl, "Befehl kopiert.")))
        for i, (text, befehl_fn) in enumerate(aktionen):
            knopf = ttk.Button(self.e_knoepfe, text=text, command=befehl_fn,
                               style="Akzent.TButton" if i == 0 else "TButton")
            knopf.pack(side="left", padx=(0, 6))
            if text in TIPPS:
                self.tooltip.anmelden(knopf, TIPPS[text])

    def _paket_quelle(self, paket: str) -> str | None:
        """None = nicht installiert, sonst der Installer (kann leer sein)."""
        if "package:" not in self.handy.shell(f"pm path {paket}")[1]:
            return None
        # Ohne grep -m1: das vorzeitige Ende ließe dumpsys eine Fehlermeldung schreiben
        _, out = self.handy.shell(f"dumpsys package {paket} 2>/dev/null | "
                                  "grep -E 'installerPackageName|initiatingPackageName'")
        werte = dict(z.strip().split("=", 1) for z in out.splitlines() if "=" in z)
        # Per adb install steht beim Installer „null“ (Android 14 und neuer),
        # dann verrät initiatingPackageName die Herkunft.
        for schluessel in ("installerPackageName", "initiatingPackageName"):
            wert = werte.get(schluessel, "").strip()
            if wert and wert != "null":
                return wert
        return ""

    @staticmethod
    def _quelle_name(installer: str) -> str:
        return {"org.fdroid.fdroid": "F-Droid", "com.android.vending": "Google Play",
                "com.android.shell": "per USB installiert",
                "com.android.packageinstaller": "APK-Datei",
                "com.google.android.packageinstaller": "APK-Datei"}.get(
            installer, installer or "unbekannt")

    def _pruefungen(self) -> list[dict]:
        h = self.handy
        punkte: list[dict] = []

        def punkt(kennung, titel, status, info, schritte=(), befehl=None, aktionen=()):
            punkte.append({"id": kennung, "titel": titel, "status": status, "info": info,
                           "schritte": list(schritte), "befehl": befehl,
                           "aktionen": list(aktionen)})

        def wartet(kennung, titel, worauf):
            punkt(kennung, titel, "wartet", f"Wird geprüft, sobald {worauf} erledigt ist.")

        # ----- PC -----
        adb = finde_adb()
        if adb:
            punkt("adb", "PC: ADB installiert", "ok", f"Gefunden: {adb}")
        else:
            punkt("adb", "PC: ADB installiert", "fehler",
                  "ADB fehlt. Ohne ADB kann das Programm nicht mit dem Handy sprechen.",
                  ["Ein Terminal öffnen (Strg+Alt+T).",
                   "Den Befehl unten eingeben und mit dem eigenen Passwort bestätigen.",
                   "Danach hier „Jetzt prüfen“ drücken."], "sudo apt install adb")
        if shutil.which("ssh") and shutil.which("ssh-keygen"):
            punkt("ssh", "PC: SSH installiert", "ok", "ssh und ssh-keygen sind vorhanden.")
        else:
            punkt("ssh", "PC: SSH installiert", "fehler",
                  "SSH fehlt. Es wird für Termux-Befehle, Kamera, Standort und Co. gebraucht.",
                  ["Ein Terminal öffnen (Strg+Alt+T).", "Den Befehl unten ausführen."],
                  "sudo apt install openssh-client")

        # ----- USB -----
        z = h.zustand() if adb else "kein adb"
        usb_ok = z == "device"
        titel = "Handy per USB verbunden"
        if usb_ok:
            art = "USB" if h.ist_usb() else "WLAN"
            punkt("usb", titel, "ok", f"{h.modell()} ist über {art} verbunden.")
        elif not adb:
            wartet("usb", titel, "ADB auf dem PC")
        elif z == "unauthorized":
            punkt("usb", titel, "fehler",
                  "Das Handy ist angesteckt, wartet aber auf deine Erlaubnis für diesen PC.",
                  ["Handy entsperren.",
                   "Auf dem Handy steht „USB-Debugging zulassen?“. „Von diesem Computer "
                   "immer zulassen“ ankreuzen und „Zulassen“ tippen.",
                   "Erscheint keine Frage: USB-Kabel ab- und wieder anstecken.",
                   "Hilft das nicht: In den Entwickleroptionen „USB-Debugging-"
                   "Autorisierungen widerrufen“ tippen, dann neu anstecken."],
                  aktionen=[("ADB neu starten", self.adb_neustart)])
        elif z.startswith("no permissions") or "permission" in z:
            punkt("usb", titel, "fehler",
                  "Linux erlaubt dem Programm keinen Zugriff auf das Handy (USB-Regeln fehlen).",
                  ["Ein Terminal öffnen (Strg+Alt+T).",
                   "Den Befehl unten ausführen. Er installiert die Android-USB-Regeln und "
                   "nimmt dich in die Gruppe plugdev auf.",
                   "Einmal ab- und wieder anmelden (oder den PC neu starten).",
                   "USB-Kabel neu anstecken."],
                  "sudo apt install android-sdk-platform-tools-common && "
                  "sudo usermod -aG plugdev $USER")
        elif z == "offline":
            punkt("usb", titel, "fehler", "Das Handy meldet sich, antwortet aber nicht.",
                  ["USB-Kabel ab- und wieder anstecken.",
                   "Hilft das nicht: „ADB neu starten“ drücken.",
                   "Notfalls am Handy USB-Debugging aus- und wieder einschalten."],
                  aktionen=[("ADB neu starten", self.adb_neustart)])
        else:
            hersteller = usb_handy_vermutet()
            if hersteller:
                punkt("usb", titel, "fehler",
                      f"Ein {hersteller}-Handy steckt am USB, aber USB-Debugging ist noch "
                      "aus. So schaltest du es ein:", debug_schritte(),
                      aktionen=[("ADB neu starten", self.adb_neustart)])
            else:
                punkt("usb", titel, "fehler", "Kein Handy gefunden.",
                      ["Handy mit einem USB-Datenkabel an den PC anstecken. Manche Kabel "
                       "laden nur und übertragen keine Daten, dann ein anderes probieren.",
                       "Handy entsperren. Fragt es, wofür USB genutzt werden soll: "
                       "„Dateiübertragung“ wählen."] + debug_schritte(),
                      aktionen=[("ADB neu starten", self.adb_neustart)])

        # ----- Handy -----
        if usb_ok:
            if h.gesperrt():
                punkt("sperre", "Handy entsperrt", "warn",
                      "Das Handy ist gesperrt. Gesperrt nimmt es keine Eingaben vom PC an.",
                      ["Handy entsperren (PIN, Muster oder Fingerabdruck).",
                       "Tipp: „Bildschirm bei USB anlassen“ oben rechts im Programm "
                       "verhindert, dass es sich während der Arbeit wieder sperrt."])
            else:
                punkt("sperre", "Handy entsperrt", "ok", "Das Handy ist entsperrt.")
        else:
            wartet("sperre", "Handy entsperrt", "die USB-Verbindung")

        termux = api = None
        if usb_ok:
            termux = self._paket_quelle(TERMUX_PAKET)
            api = self._paket_quelle(TERMUX_API)
            installieren_t = ("Termux automatisch installieren",
                              lambda: self.fdroid_installieren(TERMUX_PAKET))
            if termux is None:
                punkt("termux", "Termux installiert", "fehler",
                      "Termux fehlt. Es stellt die Linux-Umgebung auf dem Handy bereit.",
                      ["„Termux automatisch installieren“ drücken. Das Programm lädt Termux "
                       "von F-Droid (gut 100 MB) und installiert es per USB.",
                       "Fragt das Handy nach („Über USB installieren“, Play Protect), dort "
                       "bestätigen.",
                       "Alternativ am Handy die App F-Droid oder f-droid.org öffnen, nach "
                       "„Termux“ suchen und installieren.",
                       "Termux nicht aus dem Google Play Store nehmen. Diese Version ist "
                       "veraltet und passt nicht zu Termux:API aus F-Droid.",
                       "Nach der Installation Termux einmal öffnen und warten, bis unten "
                       "das Zeichen $ erscheint. Beim ersten Start lädt Termux Grunddateien "
                       "aus dem Internet."], aktionen=[installieren_t])
            elif termux == "com.android.vending":
                punkt("termux", "Termux installiert", "warn",
                      "Termux stammt aus dem Google Play Store. Diese Version ist veraltet.",
                      ["Termux am Handy deinstallieren (Einstellungen → Apps → Termux). "
                       "Achtung: Dateien in Termux gehen dabei verloren.",
                       "Danach „Termux automatisch installieren“ drücken."],
                      aktionen=[installieren_t])
            else:
                punkt("termux", "Termux installiert", "ok",
                      f"Installiert, Quelle: {self._quelle_name(termux)}.")
            installieren_a = ("Termux:API automatisch installieren",
                              lambda: self.fdroid_installieren(TERMUX_API))
            if api is None:
                punkt("api", "Termux:API installiert", "fehler",
                      "Termux:API fehlt. Ohne die App gehen Kamera, Standort, SMS, "
                      "Taschenlampe, Vorlesen und Co. nicht.",
                      ["„Termux:API automatisch installieren“ drücken (etwa 4 MB von "
                       "F-Droid).",
                       "Termux:API muss aus derselben Quelle stammen wie Termux, sonst "
                       "passen die Signaturen nicht zusammen.",
                       "Die App selbst muss man nicht öffnen, sie arbeitet im Hintergrund."],
                      aktionen=[installieren_a])
            elif termux and api != termux and "" not in (api, termux):
                punkt("api", "Termux:API installiert", "warn",
                      f"Termux ({self._quelle_name(termux)}) und Termux:API "
                      f"({self._quelle_name(api)}) stammen aus verschiedenen Quellen.",
                      ["Beide Apps müssen aus derselben Quelle stammen, sonst verweigert "
                       "Termux:API den Dienst.",
                       "Termux:API am Handy deinstallieren und hier neu installieren."],
                      aktionen=[installieren_a])
            else:
                punkt("api", "Termux:API installiert", "ok",
                      f"Installiert, Quelle: {self._quelle_name(api)}.")
        else:
            wartet("termux", "Termux installiert", "die USB-Verbindung")
            wartet("api", "Termux:API installiert", "die USB-Verbindung")

        ssh_ok = False
        if usb_ok and termux is not None:
            h.port_weiterleiten()
            ssh_ok = h.ssh_ok()
            if ssh_ok:
                punkt("einrichtung", "Termux für den PC eingerichtet (SSH)", "ok",
                      "SSH zu Termux steht. Alle Termux-Funktionen sind nutzbar.")
            else:
                befehl = einrichtungs_befehl(schluessel_sicherstellen())
                punkt("einrichtung", "Termux für den PC eingerichtet (SSH)", "fehler",
                      "Termux ist noch nicht für den Zugriff von diesem PC eingerichtet.",
                      ["Handy entsperren. Das Handy braucht Internet.",
                       "„Automatisch einrichten“ drücken. Das Programm öffnet Termux, startet "
                       "eine neue Sitzung und tippt die Einrichtung selbst ein: openssh, die "
                       "Termux:API-Werkzeuge und den Schlüssel für diesen PC. Das dauert "
                       "ein bis drei Minuten. Laufende Termux-Sitzungen bleiben unberührt.",
                       "Klappt das nicht (zum Beispiel bei Android 12 oder älter): "
                       "„Einrichtungsdatei aufs Handy legen“ drücken. Dann in Termux "
                       "eingeben:",
                       "  termux-setup-storage   (den Zugriff auf Dateien erlauben)",
                       "  bash ~/storage/downloads/handy-steuerung-setup.sh",
                       "Oder den Befehl unten in Termux abtippen und mit der Eingabetaste "
                       "abschicken.",
                       "Danach hier „Jetzt prüfen“ drücken."], befehl,
                      aktionen=[("Automatisch einrichten", self.verbinden),
                                ("Einrichtungsdatei aufs Handy legen",
                                 self.einrichtungsdatei_senden)])
        else:
            wartet("einrichtung", "Termux für den PC eingerichtet (SSH)", "Termux")

        if usb_ok and api is not None:
            erteilt = dict(self._rechte_lesen(TERMUX_API))
            fehlend = [r for r in API_RECHTE if r in erteilt and not erteilt[r]]
            if fehlend:
                punkt("rechte", "Berechtigungen für Termux:API", "warn",
                      f"{len(fehlend)} Berechtigung(en) fehlen: " +
                      ", ".join(r.split(".")[-1] for r in fehlend),
                      ["„Alle erteilen“ drücken. Das Programm erteilt sie per USB, nach "
                       "einer Rückfrage.",
                       "Oder am Handy: Einstellungen → Apps → Termux:API → Berechtigungen.",
                       "Ohne diese Rechte fragt das Programm bei der ersten Nutzung von "
                       "Kamera, Standort und Co. nach."],
                      aktionen=[("Alle erteilen", self.alle_rechte)])
            else:
                punkt("rechte", "Berechtigungen für Termux:API", "ok",
                      "Alle benötigten Berechtigungen sind erteilt.")
            if TERMUX_API in h.shell("settings get secure enabled_notification_listeners")[1]:
                punkt("benachrichtigung", "Benachrichtigungszugriff (optional)", "ok",
                      "Termux:API darf Benachrichtigungen lesen.")
            else:
                punkt("benachrichtigung", "Benachrichtigungszugriff (optional)", "warn",
                      "Nur nötig für „Benachrichtigungen lesen“.",
                      ["„Einstellungsseite öffnen“ drücken. Am Handy öffnet sich "
                       "„Benachrichtigungszugriff“.",
                       "Termux:API einschalten und bestätigen.",
                       "Hinweis: Damit kann Termux:API alle Benachrichtigungen lesen, auch "
                       "Nachrichten und Bestätigungscodes. Nur einschalten, wenn du die "
                       "Funktion brauchst."],
                      aktionen=[("Einstellungsseite öffnen", lambda: self._adb_aktion(
                          "am start -a android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS",
                          "Einstellungsseite am Handy geöffnet."))])
        else:
            wartet("rechte", "Berechtigungen für Termux:API", "Termux:API")
            wartet("benachrichtigung", "Benachrichtigungszugriff (optional)", "Termux:API")

        if usb_ok and termux is not None:
            ausnahmen = h.shell("dumpsys deviceidle whitelist")[1]
            if f",{TERMUX_PAKET}," in ausnahmen:
                punkt("akku", "Termux ohne Akku-Optimierung", "ok",
                      "Android hält Termux im Hintergrund nicht an.")
            else:
                punkt("akku", "Termux ohne Akku-Optimierung", "warn",
                      "Android kann Termux im Hintergrund anhalten. Dann bricht SSH ab.",
                      ["„Termux ausnehmen“ drücken.",
                       "Oder am Handy: Einstellungen → Apps → Termux → Akku → "
                       "„Nicht eingeschränkt“."],
                      aktionen=[("Termux ausnehmen", lambda: self._adb_aktion(
                          f"dumpsys deviceidle whitelist +{TERMUX_PAKET}; "
                          f"dumpsys deviceidle whitelist +{TERMUX_API}",
                          "Termux ist von der Akku-Optimierung ausgenommen."))])
        else:
            wartet("akku", "Termux ohne Akku-Optimierung", "Termux")

        if usb_ok:
            if self._prozessgrenze_aktiv():
                punkt("phantom", "Android-Prozessgrenze aufgehoben", "warn",
                      "Android beendet Termux-Programme, sobald zusammen mehr als 32 "
                      "Hintergrundprozesse laufen. Das trifft SSH, Codex und den "
                      "Linux-Desktop.",
                      ["„Grenze aufheben“ drücken. Das Programm setzt die Einstellung per "
                       "USB, nach einer Rückfrage.",
                       "Oder am Handy: Entwickleroptionen → „Einschränkungen für "
                       "untergeordnete Prozesse deaktivieren“ einschalten (ab Android 14).",
                       "Zurücknehmen geht jederzeit über dieselbe Entwickleroption."],
                      aktionen=[("Grenze aufheben", self.prozessgrenze_aufheben)])
            else:
                punkt("phantom", "Android-Prozessgrenze aufgehoben", "ok",
                      "Android begrenzt die Termux-Hintergrundprozesse nicht.")
        else:
            wartet("phantom", "Android-Prozessgrenze aufgehoben", "die USB-Verbindung")

        scrcpy = finde_scrcpy()
        if scrcpy:
            version = ausfuehren([scrcpy, "--version"], timeout=10)[1].split("\n")[0]
            punkt("scrcpy", "PC: scrcpy (Bildschirm am PC)", "ok", version or scrcpy)
        else:
            punkt("scrcpy", "PC: scrcpy (Bildschirm am PC)", "warn",
                  "scrcpy fehlt. Es wird für alle Funktionen im Reiter Bildschirm gebraucht.",
                  ["„scrcpy automatisch installieren“ drücken. Das Programm lädt die "
                   "offizielle Version von GitHub, prüft die Prüfsumme und installiert sie "
                   "in ~/.local, ohne Passwort.",
                   "Oder über die Paketverwaltung mit dem Befehl unten (oft eine ältere "
                   "Version)."], "sudo apt install scrcpy",
                  aktionen=[("scrcpy automatisch installieren", self.scrcpy_installieren)])
        return punkte

    # ---------- Aktionen des Assistenten ----------
    def _nach_aktion_pruefen(self) -> None:
        self.meldungen.put(("aufruf", self._einrichtung_pruefen))

    def adb_neustart(self) -> None:
        def ablauf():
            ausfuehren([self.handy.adb, "kill-server"], timeout=15)
            rc, out = ausfuehren([self.handy.adb, "start-server"], timeout=30)
            self.melden("ADB neu gestartet." if rc == 0 else f"Fehler: {out}",
                        "gut" if rc == 0 else "fehler")
            self._nach_aktion_pruefen()
        self._hg(ablauf)

    def fdroid_installieren(self, paket: str) -> None:
        name = "Termux" if paket == TERMUX_PAKET else "Termux:API"
        if not self._ja(f"{name} von F-Droid (f-droid.org) herunterladen und per USB auf dem "
                        "Handy installieren?\n\nFragt das Handy nach („Über USB installieren“ "
                        "oder Play Protect), dort bestätigen."):
            return

        def ablauf():
            try:
                url = fdroid_apk_url(paket)
                ziel = Path(tempfile.gettempdir()) / f"{paket}.apk"
                self.melden(f"Lade {name} von F-Droid ...")
                herunterladen(url, ziel, self.melden)
                self.melden(f"Installiere {name} auf dem Handy ...")
                rc, out = self.handy.adb_cmd("install", "-r", str(ziel), timeout=900)
                ziel.unlink(missing_ok=True)
                if "Success" in out:
                    self.melden(f"{name} installiert.", "gut")
                    if paket == TERMUX_PAKET:
                        self.handy.termux_starten()
                        self.melden("Termux ist geöffnet und lädt beim ersten Start seine "
                                    "Grunddateien. Warte, bis unten das Zeichen $ erscheint.")
                elif "UPDATE_INCOMPATIBLE" in out or "SIGNATURES" in out:
                    self.melden(f"Fehler: Auf dem Handy ist {name} aus einer anderen Quelle "
                                "installiert. Bitte diese Version zuerst am Handy "
                                "deinstallieren.")
                else:
                    self.melden(f"Fehler bei der Installation: {out[-300:]}")
            except Exception as fehler:
                self.melden(f"Fehler beim Herunterladen: {fehler}")
            self._nach_aktion_pruefen()
        self._hg(ablauf)

    def einrichtungsdatei_senden(self) -> None:
        def ablauf():
            skript = ("#!/data/data/com.termux/files/usr/bin/bash\n"
                      "# Richtet Termux für die Handy-Steuerung ein\n"
                      + einrichtungs_befehl(schluessel_sicherstellen()) +
                      "\necho\necho 'Fertig. Am PC jetzt „Jetzt prüfen“ drücken.'\n")
            lokal = Path(tempfile.gettempdir()) / "handy-steuerung-setup.sh"
            lokal.write_text(skript, encoding="utf-8")
            rc, out = self.handy.adb_cmd("push", str(lokal),
                                         "/sdcard/Download/handy-steuerung-setup.sh")
            lokal.unlink(missing_ok=True)
            if rc == 0:
                self.melden("Einrichtungsdatei liegt im Download-Ordner des Handys. In Termux "
                            "eingeben: termux-setup-storage, dann "
                            "bash ~/storage/downloads/handy-steuerung-setup.sh", "gut")
            else:
                self.melden(f"Fehler: {out}")
        self._hg(ablauf)

    def scrcpy_installieren(self) -> None:
        if platform.machine().lower() not in ("x86_64", "amd64"):
            self.melden("Fehler: Die automatische Installation gibt es nur für x86_64. "
                        "Bitte „sudo apt install scrcpy“ verwenden.")
            return
        if not self._ja("scrcpy von GitHub (Genymobile/scrcpy) herunterladen und in "
                        "~/.local installieren?"):
            return

        def ablauf():
            try:
                info = json_laden(
                    "https://api.github.com/repos/Genymobile/scrcpy/releases/latest")
                dateien = {a["name"]: a["browser_download_url"] for a in info["assets"]}
                name = next(n for n in dateien if n.startswith("scrcpy-linux-x86_64")
                            and n.endswith(".tar.gz"))
                ordner = Path(tempfile.mkdtemp(prefix="scrcpy-"))
                archiv = ordner / name
                self.melden(f"Lade {name} ...")
                herunterladen(dateien[name], archiv, self.melden)
                summen = ordner / "SHA256SUMS.txt"
                herunterladen(dateien["SHA256SUMS.txt"], summen)
                soll = next(z.split()[0] for z in summen.read_text().splitlines()
                            if z.strip().endswith(name))
                ist = hashlib.sha256(archiv.read_bytes()).hexdigest()
                if soll != ist:
                    self.melden("Fehler: Die Prüfsumme stimmt nicht. Abgebrochen.")
                    return
                ziel = Path.home() / ".local" / "opt"
                ziel.mkdir(parents=True, exist_ok=True)
                with tarfile.open(archiv) as tar:
                    for eintrag in tar.getmembers():
                        if eintrag.name.startswith(("/", "..")) or ".." in eintrag.name:
                            raise RuntimeError("Unsicherer Pfad im Archiv")
                    try:
                        tar.extractall(ordner / "entpackt", filter="data")
                    except TypeError:   # Python vor 3.12
                        tar.extractall(ordner / "entpackt")
                quelle = next((ordner / "entpackt").iterdir())
                shutil.rmtree(ziel / "scrcpy", ignore_errors=True)
                shutil.move(str(quelle), str(ziel / "scrcpy"))
                shutil.rmtree(ordner, ignore_errors=True)
                starter = Path.home() / ".local" / "bin" / "scrcpy"
                starter.parent.mkdir(parents=True, exist_ok=True)
                starter.write_text("#!/bin/sh\n# scrcpy aus ~/.local/opt, nutzt das System-adb\n"
                                   "[ -x /usr/bin/adb ] && export ADB=/usr/bin/adb\n"
                                   'exec "$HOME/.local/opt/scrcpy/scrcpy" "$@"\n')
                starter.chmod(0o755)
                self.melden(f"scrcpy {info.get('tag_name', '')} installiert.", "gut")
            except Exception as fehler:
                self.melden(f"Fehler bei der scrcpy-Installation: {fehler}")
            self._nach_aktion_pruefen()
        self._hg(ablauf)

    # ======================================================================
    # Erklärungen und Zwischenablage
    # ======================================================================
    def _tipps_anmelden(self, eltern) -> None:
        """Hängt an alle Knöpfe und markierten Felder eine Erklärung."""
        for kind in eltern.winfo_children():
            tipp = getattr(kind, "_tipp", None)
            if tipp is None and isinstance(kind, (ttk.Button, tk.Checkbutton)):
                tipp = lambda k=kind: TIPPS.get(str(k.cget("text")))
            if tipp:
                self.tooltip.anmelden(kind, tipp)
            self._tipps_anmelden(kind)

    def _menue(self) -> tk.Menu:
        return tk.Menu(self, tearoff=0, bg=FARBE["bg2"], fg=FARBE["text"],
                       activebackground=FARBE["akzent"], activeforeground="#ffffff",
                       disabledforeground=FARBE["text2"], relief="flat", borderwidth=1)

    def _zwischenablage_einrichten(self) -> None:
        for klasse in ("Entry", "TEntry", "Text", "TCombobox"):
            self.bind_class(klasse, "<Button-3>", self._kontextmenue, add="+")
        for klasse in ("Entry", "TEntry", "Text"):
            self.bind_class(klasse, "<Control-a>", self._alles_markieren)
            self.bind_class(klasse, "<Control-A>", self._alles_markieren)
        for klasse in ("Entry", "TEntry"):
            self.bind_class(klasse, "<<Paste>>", self._feld_einfuegen)
        # Auch mit gedrückter Umschalttaste (Feststelltaste) kopieren und einfügen
        self.event_add("<<Copy>>", "<Control-C>")
        self.event_add("<<Paste>>", "<Control-V>")
        self.event_add("<<Cut>>", "<Control-X>")

    @staticmethod
    def _ist_schreibbar(w) -> bool:
        try:
            return str(w.cget("state")) not in ("disabled", "readonly")
        except tk.TclError:
            return True

    @staticmethod
    def _hat_auswahl(w) -> bool:
        try:
            if isinstance(w, tk.Text):
                return bool(w.tag_ranges("sel"))
            return bool(w.selection_present())
        except tk.TclError:
            return False

    def _feld_einfuegen(self, ereignis):
        """Einfügen in Eingabefelder: ersetzt eine Markierung (Tk macht das unter X11 nicht)."""
        w = ereignis.widget
        if not self._ist_schreibbar(w):
            return "break"
        try:
            text = w.clipboard_get()
        except tk.TclError:
            return "break"
        if self._hat_auswahl(w):
            w.delete("sel.first", "sel.last")
        w.insert("insert", text.replace("\r", "").replace("\n", " "))
        return "break"

    def _alles_markieren(self, ereignis):
        w = ereignis.widget
        if isinstance(w, tk.Text):
            w.tag_add("sel", "1.0", "end-1c")
            w.mark_set("insert", "end")
        else:
            w.selection_range(0, "end")
            w.icursor("end")
        return "break"

    def _kontextmenue(self, ereignis) -> None:
        w = ereignis.widget
        w.focus_set()
        schreibbar = self._ist_schreibbar(w)
        auswahl = self._hat_auswahl(w)
        try:
            ablage = bool(self.clipboard_get())
        except tk.TclError:
            ablage = False
        an = lambda bed: "normal" if bed else "disabled"
        m = self._menue()
        m.add_command(label="Ausschneiden", accelerator="Strg+X",
                      state=an(schreibbar and auswahl),
                      command=lambda: w.event_generate("<<Cut>>"))
        m.add_command(label="Kopieren", accelerator="Strg+C", state=an(auswahl),
                      command=lambda: w.event_generate("<<Copy>>"))
        m.add_command(label="Einfügen", accelerator="Strg+V",
                      state=an(schreibbar and ablage),
                      command=lambda: w.event_generate("<<Paste>>"))
        m.add_separator()
        m.add_command(label="Alles markieren", accelerator="Strg+A",
                      command=lambda: self._alles_markieren(type("E", (), {"widget": w})))
        if isinstance(w, tk.Text):
            m.add_command(label="Alles kopieren", command=lambda: self._in_ablage(
                w.get("1.0", "end-1c"), "Gesamten Text kopiert."))
        try:
            m.tk_popup(ereignis.x_root, ereignis.y_root)
        finally:
            m.grab_release()

    def _in_ablage(self, text: str, meldung: str | None = None) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        if meldung:
            self.melden(meldung)

    def _status_menue(self, ereignis) -> None:
        text = (f"Handy: {self.var_geraet.get()}\nAkku: {self.var_akku.get()}\n"
                f"SSH/Termux: {self.var_ssh.get()}")
        m = self._menue()
        m.add_command(label="Status kopieren",
                      command=lambda: self._in_ablage(text, "Status kopiert."))
        try:
            m.tk_popup(ereignis.x_root, ereignis.y_root)
        finally:
            m.grab_release()

    def _baum_kopieren(self, baum):
        if baum is self.app_liste:
            texte = list(baum.selection())
        else:
            texte = [self._voll(e["name"]) for e in self._auswahl()]
        if texte:
            self._in_ablage("\n".join(texte), f"{len(texte)} Einträge kopiert.")
        return "break"

    def _baum_menue(self, ereignis, baum, eintraege) -> None:
        zeile = baum.identify_row(ereignis.y)
        if zeile and zeile not in baum.selection():
            baum.selection_set(zeile)
        baum.focus_set()
        m = self._menue()
        for text, befehl in eintraege:
            if text == "-":
                m.add_separator()
            else:
                m.add_command(label=text, command=befehl)
        try:
            m.tk_popup(ereignis.x_root, ereignis.y_root)
        finally:
            m.grab_release()

    def _beenden(self) -> None:
        if self.logcat_proz and self.logcat_proz.poll() is None:
            self.logcat_proz.terminate()
        if self.aufnahme and self.aufnahme.poll() is None:
            self.aufnahme.send_signal(signal.SIGINT)
        self.destroy()


def main() -> None:
    app = App()
    # Listen beim ersten Anzeigen der Reiter füllen
    def reiterwechsel(_e):
        name = app.reiter.tab(app.reiter.select(), "text")
        if name == "Apps" and not app.alle_apps:
            app.apps_laden()
        elif name == "Dateien" and not app.datei_liste.get_children():
            app.datei_gehe(app.datei_pfad)
        elif name == "Bildschirm":
            app.anzeige_lesen()
    app.reiter.bind("<<NotebookTabChanged>>", reiterwechsel)
    app.mainloop()


if __name__ == "__main__":
    main()
