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
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from urllib.parse import unquote, urlparse
from tkinter import filedialog, messagebox, scrolledtext, ttk
from tkinter import font as tkfont

APP_TITEL = "Handy-Steuerung (USB + Termux)"
SSH_PORT = 8022
SSH_SCHLUESSEL = Path.home() / ".ssh" / "termux_ed25519"
TERMUX_PAKET = "com.termux"
TERMUX_API = "com.termux.api"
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
    "WhatsApp-Medien": "Springt zu den WhatsApp-Bildern, -Videos und -Sprachnachrichten.",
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
        return self.shell("dumpsys activity activities | grep -m1 topResumedActivity",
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
        rc, out = self.shell(f"ls -la {shlex.quote(pfad.rstrip('/') + '/')}", timeout=20)
        if rc != 0:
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
    def ssh_basis(self) -> list[str]:
        return ["ssh", "-i", str(SSH_SCHLUESSEL), "-p", str(SSH_PORT),
                "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=accept-new",
                "-o", "ConnectTimeout=5", "localhost"]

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

        if not finde_adb():
            messagebox.showerror(APP_TITEL, "adb wurde nicht gefunden.\n\n"
                                 "Installieren mit: sudo apt install adb")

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
        ttk.Button(rechts, text="Verbinden", style="Akzent.TButton",
                   command=self.verbinden).pack(anchor="e")
        self._haekchen(rechts, "Bildschirm bei USB anlassen", self.var_anlassen,
                       self._anlassen_umschalten).pack(anchor="e", pady=(6, 0))

        self.reiter = ttk.Notebook(self)
        self.reiter.pack(fill="both", expand=True, padx=10, pady=4)
        for titel, aufbau in [("Start", self._reiter_start),
                              ("Bildschirm", self._reiter_bildschirm),
                              ("Steuerung", self._reiter_steuerung),
                              ("Apps", self._reiter_apps),
                              ("Dateien", self._reiter_dateien),
                              ("Termux", self._reiter_termux),
                              ("System", self._reiter_system)]:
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
            ("Kamera-Fotos holen", lambda: self._ordner_holen_dialog("/sdcard/DCIM/Camera")),
            ("Screenshots holen",
             lambda: self._ordner_holen_dialog("/sdcard/DCIM/Screenshots")),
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
        self.app_liste = ttk.Treeview(rahmen, columns=("paket",), show="headings",
                                      height=10, selectmode="browse")
        self.app_liste.heading("paket", text="Paketname")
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
            ("-", None),
            ("Paketname kopieren", lambda: self._baum_kopieren(self.app_liste)),
        ]))
        self.app_liste._tipp = ("Doppelklick startet die App. Strg+C kopiert den Paketnamen, "
                                "Rechtsklick öffnet ein Menü.")
        self.alle_apps: list[str] = []

        knoepfe = ttk.Frame(s)
        knoepfe.grid(row=1, column=1, sticky="ns", padx=(8, 0))
        for text, aktion, stil in [
            ("Starten", "starten", "TButton"), ("Beenden", "beenden", "TButton"),
            ("App-Info am Handy", "info", "TButton"), ("APK sichern", "sichern", "TButton"),
            ("Cache/Daten löschen", "leeren", "Gefahr.TButton"),
            ("Deinstallieren", "deinstallieren", "Gefahr.TButton"),
        ]:
            ttk.Button(knoepfe, text=text, style=stil,
                       command=lambda a=aktion: self._app_aktion(a)).pack(fill="x", pady=2)
        ttk.Separator(knoepfe).pack(fill="x", pady=8)
        ttk.Button(knoepfe, text="APK installieren ...",
                   command=self.apk_installieren).pack(fill="x", pady=2)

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
        for text, pfad in [("Kamera", "/sdcard/DCIM/Camera"),
                           ("Screenshots", "/sdcard/DCIM/Screenshots"),
                           ("Downloads", "/sdcard/Download"),
                           ("Dokumente", "/sdcard/Documents"),
                           ("WhatsApp-Medien",
                            "/sdcard/Android/media/com.whatsapp/WhatsApp/Media")]:
            ttk.Button(knoepfe, text=text,
                       command=lambda p=pfad: self.datei_gehe(p)).pack(fill="x", pady=1)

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
                "Netzwerk", "ip -br addr; echo; dumpsys wifi | grep -m1 'mWifiInfo'")),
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
        fenster.geometry("900x600")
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
        while True:
            try:
                z = self.handy.zustand()
                if z == "device":
                    if letzter != "device":
                        self.melden(f"Handy erkannt ({self.handy.serial}).", "gut")
                        if self.handy.ist_usb():
                            self.handy.port_weiterleiten()
                            if self.var_anlassen.get():
                                self.handy.bildschirm_anlassen(True)
                    geraet = self.handy.modell()
                    if not self.handy.ist_usb():
                        geraet += "  [WLAN]"
                    akku = self.handy.akku()
                    self.ssh_bereit = self.handy.ssh_ok()
                    if self.ssh_bereit:
                        ssh, stufe = "bereit", "gut"
                    else:
                        ssh, stufe = "nicht verbunden (Verbinden drücken)", "warn"
                elif z == "unauthorized":
                    geraet, akku, ssh, stufe = ("USB-Debugging am Handy erlauben!", "-",
                                                "-", "fehler")
                    self.ssh_bereit = False
                else:
                    geraet = "nicht angeschlossen" if z == "kein Gerät" else z
                    akku, ssh, stufe = "-", "-", "fehler"
                    self.ssh_bereit = False
                if letzter == "device" and z != "device":
                    self.melden(f"Verbindung getrennt: {geraet}", "fehler")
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
        if self.var_anlassen.get() and h.ist_usb():
            h.bildschirm_anlassen(True)

        rc, out = h.port_weiterleiten()
        if rc != 0:
            self.melden(f"Fehler bei der Portweiterleitung: {out}")
            return
        oeffentlich = schluessel_sicherstellen()

        if h.ssh_ok():
            self._fertig()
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
        h.tippen(
            "yes | pkg update && pkg install -y openssh termux-api termux-services && "
            "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
            f"echo {oeffentlich} >> ~/.ssh/authorized_keys && "
            "chmod 600 ~/.ssh/authorized_keys && sshd; sv-enable sshd"
        )
        if self._warten(h.ssh_ok, 300, "Warte auf Abschluss der Einrichtung ..."):
            self._fertig()
        else:
            self.melden("Fehler: SSH ist nicht erreichbar. Bitte in Termux nachsehen, "
                        "ob eine Fehlermeldung steht.")

    def _fertig(self) -> None:
        self.ssh_bereit = True
        self.melden("SSH zu Termux steht. Alle Funktionen sind bereit.", "gut")

    def _anlassen_umschalten(self) -> None:
        an = self.var_anlassen.get()
        self._hg(lambda: self.handy.bildschirm_anlassen(an),
                 "Bildschirm bleibt bei USB an." if an
                 else "Bildschirm geht wieder normal aus.")

    # ======================================================================
    # Allgemeine Aktionen
    # ======================================================================
    def _adb_aktion(self, befehl: str, ok_text: str | None = None) -> None:
        def ablauf():
            rc, out = self.handy.shell(befehl)
            if rc != 0 or (out and "rror" in out):
                self.melden(f"Fehler: {out or 'Code ' + str(rc)}")
            elif ok_text:
                self.melden(ok_text, "gut")
        self._hg(ablauf)

    def _adb_anzeigen(self, titel: str, befehl: str) -> None:
        self._hg(lambda: self.zeigen(titel, self.handy.shell(befehl, timeout=60)[1]))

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
        self.reiter.select(5)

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
        self.reiter.select(5)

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
            if text.isascii() and "\n" not in text:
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
        if any(a.startswith(("--no-video", "--video-source=camera", "--new-display"))
               for a in argumente):
            argumente.remove("--stay-awake")
        umgebung = dict(os.environ, ADB=self.handy.adb)
        log = Path(tempfile.gettempdir()) / "handy-steuerung-scrcpy.log"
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
        ssh_befehl = ["ssh", "-i", str(SSH_SCHLUESSEL), "-p", str(SSH_PORT),
                      "-o", "IdentitiesOnly=yes", "localhost"]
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

        def ablauf():
            _, out = self.handy.shell("pm list packages" + ("" if system else " -3"),
                                      timeout=30)
            pakete = sorted(z.split(":", 1)[1].strip() for z in out.splitlines()
                            if z.startswith("package:"))
            self.meldungen.put(("apps", pakete))
        self._hg(ablauf)

    def _apps_filtern(self) -> None:
        suche = self.var_app_filter.get().lower()
        self.app_liste.delete(*self.app_liste.get_children())
        treffer = [p for p in self.alle_apps if suche in p.lower()]
        for p in treffer:
            self.app_liste.insert("", "end", iid=p, values=(p,))
        self.lbl_apps.configure(text=f"{len(treffer)} von {len(self.alle_apps)} Apps")

    def _app_aktion(self, aktion: str) -> None:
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

    def _ordner_holen_dialog(self, quelle: str) -> None:
        ziel = filedialog.askdirectory(parent=self, title=f"Zielordner für {quelle}")
        if ziel:
            self._hg(lambda: self._holen([quelle], ziel))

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
