# Handy-Steuerung (USB + Termux)

Ein Linux-Programm mit dunkler Oberfläche, das ein Android-Handy über das USB-Kabel steuert. Bildschirm, Dateien, Apps und Tasten laufen über ADB. Befehle und die Funktionen von Termux:API (Kamera, Mikrofon, Standort, SMS und mehr) laufen über SSH in Termux, getunnelt durch dieselbe USB-Verbindung. Das Handy braucht dafür kein Root und kein WLAN.

Geschrieben in Python mit Tkinter, ohne weitere Python-Pakete.

## Installation

PC (Debian, Ubuntu, Linux Mint):

```sh
sudo apt install python3-tk adb openssh-client
git clone https://github.com/ghostfanman/handy-usb-termux.git
cd handy-usb-termux
./starten.sh
```

Optional für die Bildschirmfunktionen: [scrcpy](https://github.com/Genymobile/scrcpy) 3 oder neuer. Das Programm sucht zuerst `~/.local/bin/scrcpy`, dann im `PATH`.

Handy:

1. Entwickleroptionen einschalten und **USB-Debugging** aktivieren.
2. [Termux](https://f-droid.org/packages/com.termux/) und [Termux:API](https://f-droid.org/packages/com.termux.api/) aus derselben Quelle installieren (zum Beispiel beide von F-Droid).
3. Termux einmal öffnen. openssh, termux-api und termux-services richtet das Programm beim ersten Verbinden selbst ein.

## Einrichtung mit Assistent

Beim Start sucht das Programm das Handy automatisch. Ist etwas noch nicht bereit, öffnet sich der Einrichtungs-Assistent (später jederzeit über den Knopf **Einrichtung**). Er prüft alle paar Sekunden:

- PC: ADB, SSH, scrcpy
- USB-Verbindung: kein Handy, Handy steckt aber USB-Debugging ist aus (erkennt Samsung, Google, Xiaomi und weitere am USB-Anschluss), Erlaubnis am Handy fehlt, fehlende USB-Rechte unter Linux, Verbindung hängt
- Handy: gesperrt, Termux und Termux:API installiert und aus derselben Quelle, Termux für den PC eingerichtet, Berechtigungen, Benachrichtigungszugriff, Akku-Optimierung, Android-Prozessgrenze (Android beendet sonst Termux-Programme, sobald mehr als 32 Hintergrundprozesse laufen)

Zu jedem offenen Punkt zeigt er eine nummerierte Anleitung und, wo es geht, einen Knopf, der den Schritt erledigt: Termux und Termux:API von F-Droid herunterladen und per USB installieren, Termux automatisch einrichten, Einrichtungsskript aufs Handy legen, Berechtigungen erteilen, scrcpy von GitHub installieren (mit Prüfsumme), ADB neu starten.

Ist alles eingerichtet, verbindet sich das Programm beim Anstecken selbst: Es leitet den Port weiter, öffnet Termux und wartet auf sshd.

## Ablauf

1. Handy per USB anstecken. Beim ersten Mal am Handy „USB-Debugging zulassen“ bestätigen.
2. Im Programm auf **Verbinden** drücken und das Handy entsperren, falls es gesperrt ist.
3. Das Programm leitet Port 8022 weiter, startet Termux und prüft SSH. Läuft sshd nicht, öffnet es eine neue Termux-Sitzung (Strg+Alt+C) und tippt `sshd` ein. Fehlt openssh ganz, tippt es die komplette Ersteinrichtung ein.

Bereits laufende Termux-Sitzungen bleiben unberührt, weil das Programm immer in einer neuen Sitzung tippt. Danach startet sshd über termux-services automatisch mit Termux, das Eintippen ist dann nicht mehr nötig.

## Funktionen (Registerkarten)

- **Start:** die wichtigsten Aktionen auf einen Blick, dazu „Codex starten“: sucht den KI-Agenten Codex in Termux oder in einer proot-distro-Umgebung und startet ihn sichtbar in einer neuen Termux-Sitzung. „Linux-Desktop starten“ und „beenden“: grafischer XFCE-Desktop aus einer proot-distro-Umgebung in der App Termux:X11. „Desktop-Symbol aufs Handy“: Symbol, das den Desktop direkt am Handy startet
- **Bildschirm:** scrcpy in vielen Varianten (Handydisplay aus, nur ansehen, Vollbild, echte Tastatur, virtueller zweiter Bildschirm, Handykamera als Bild, Handy-Ton oder Mikrofon am PC), Screenshot, Bildschirmaufnahme mit Ton (`~/Videos/Handy-Aufnahmen`), Helligkeit, Bildschirm-Timeout, Dunkelmodus, automatisches Drehen
- **Steuerung:** Home, Zurück, letzte Apps, Ein-/Aus, Lautstärke, Medientasten, Wischen, Benachrichtigungs- und Schnelleinstellungsleiste, Text eingeben (auch Umlaute über die Zwischenablage), Adresse öffnen, Nummer wählen, auf Koordinaten tippen oder lange drücken, Entsperren per Wischen (ohne PIN)
- **Apps:** alle Apps durchsuchen, mit Status (Nutzer- oder Systemapp, deaktiviert, ruht bis zur Nutzung), starten, beenden, App-Info, App-Details, APK sichern, Daten löschen, deinstallieren, APKs installieren (auch Split-APKs). Tiefer: Laufzeit-Berechtigungen einzeln erteilen und entziehen, Apps deaktivieren und aktivieren, vorinstallierte Apps für den Nutzer entfernen und wiederherstellen, Akku-Optimierung und Hintergrundbetrieb je App
- **Dateien:** Dateibrowser für den Handyspeicher mit Kopieren in beide Richtungen, am PC öffnen (Doppelklick), neuer Ordner, umbenennen, löschen, Schnellzugriff auf Kamera, Screenshots, Downloads, WhatsApp-Medien
- **Termux:** Befehle mit Verlauf (Pfeiltasten), Foto mit Rück- oder Frontkamera, 10 s Mikrofonaufnahme, Standort mit Karte, Zwischenablage, Toast, Benachrichtigungen, SMS lesen und senden, Anrufliste, Kontakte, WLAN-Infos, Sensoren, Lautstärken, Wakelock, Pakete aktualisieren
- **System:** WLAN, mobile Daten, Bluetooth, Flugmodus, Nicht stören, Lautstärken, Systeminfo, Akku-Details, Prozesse, Netzwerk, Logcat speichern, kabellos verbinden (WLAN-ADB), Neustart, Ausschalten
- **Erweitert:** Animationen, Schriftgröße, Berührungen und Zeigerposition anzeigen, Auflösung und Pixeldichte, Termux von der Akku-Optimierung ausnehmen, Tiefschlaf (Doze) testen, Wakelocks, Temperaturen, Akkustatistik, privates DNS, Datensparmodus, gespeicherte WLANs, PC-Ports am Handy freigeben (adb reverse), Einstellungs-Editor für alle system-, secure- und global-Werte, versteckte Einstellungsseiten, Aktivitäten starten, Broadcasts, größte Dateien, Arbeitsspeicher je App, Fehlerbericht, Demo-Modus der Statusleiste
- **ADB-Shell:** beliebige Shell-Befehle mit Verlauf und Logcat live mit Textfilter und Wichtigkeitsstufe

Riskante Aktionen (Löschen, Deinstallieren, Deaktivieren, Entfernen für den Nutzer, Daten löschen, Einstellungen ändern, Auflösung, SMS senden, Neustart, Ausschalten) fragen vorher nach.

## Bedienung

- **Erklärungen:** Maus kurz über einen Knopf oder ein Feld halten, dann erscheint ein Hinweis.
- **Kopieren und Einfügen** in allen Eingabefeldern, im Protokoll, in der Termux-Ausgabe und in Ergebnisfenstern: Strg+C, Strg+V, Strg+X, Strg+A oder Rechtsklick-Menü. Im Protokoll erst mit der Maus markieren, dann Strg+C.
- **Apps-Liste:** Strg+C kopiert den Paketnamen, Rechtsklick öffnet ein Menü.
- **Dateiliste:** Strg+C kopiert die Handy-Pfade. Im Dateimanager kopierte Dateien mit Strg+V aufs Handy in den angezeigten Ordner einfügen. Entf löscht, F2 benennt um, Rechtsklick öffnet ein Menü.
- **Statuszeilen:** Rechtsklick kopiert den Status.

## Voraussetzungen

- PC: Linux, Python 3.10 oder neuer mit Tkinter, `adb`, `ssh`, optional `scrcpy`
- Handy: Termux und die App Termux:API. Fehlt Termux:API eine Berechtigung (Kamera, Mikrofon, Standort, SMS ...), fragt das Programm nach und erteilt sie per ADB. Alle auf einmal: Reiter Termux, „Alle API-Berechtigungen erteilen“. Für den Standort braucht Termux:API auch den Hintergrund-Standort, weil es ohne sichtbares Fenster abfragt.
- SSH-Schlüssel: `~/.ssh/termux_ed25519` (wird bei Bedarf angelegt)

## Hinweise

- Gesperrtes Handy: Eingaben kommen nicht an. Die Option „Bildschirm bei USB anlassen“ verhindert, dass es sich während der Arbeit sperrt.
- sshd startet über termux-services automatisch, sobald Termux eine Sitzung öffnet.
- Die Tastenkombination für eine neue Termux-Sitzung (`input keycombination`) gibt es ab Android 13.
- Benachrichtigungen lesen braucht den Benachrichtigungszugriff für Termux:API. Den schaltest du selbst am Handy ein, das Programm öffnet dafür die richtige Einstellungsseite.
- Die Zwischenablage des Handys darf seit Android 10 nur die App im Vordergrund lesen. Solange scrcpy läuft, gleicht es die Zwischenablage zwischen Handy und PC automatisch ab.

## Linux-Desktop auf dem Handy (optional)

Für die Knöpfe „Linux-Desktop starten“ und „beenden“:

1. App [Termux:X11](https://github.com/termux/termux-x11/releases) installieren.
2. In Termux: `pkg install x11-repo && pkg install termux-x11-nightly pulseaudio proot-distro`
3. Debian einrichten: `proot-distro install debian`, dann in Debian (`proot-distro login debian`): `apt install xfce4 xfce4-terminal dbus-x11 firefox-esr`
4. Die Darstellung stellt der Knopf selbst ein, damit der Desktop wie auf einem normalen Monitor aussieht: Querformat, 1920 × 1080 und Touchpad-Bedienung (tippen = Linksklick, mit zwei Fingern tippen = Rechtsklick, mit zwei Fingern wischen = scrollen). Unten erscheint eine schmale Tastenleiste (Tastatursymbol, ESC, TAB, CTRL, ALT, Pfeile). Das Tastatursymbol ganz links blendet die Handytastatur ein, ebenso die Zurück-Taste. Nach unten wischen blendet die Leiste aus und wieder ein.
5. Im Einrichtungs-Assistenten die Android-Prozessgrenze aufheben, sonst beendet Android Termux-Programme, sobald der Desktop läuft.
6. Optional ein Symbol auf dem Handy, das den Desktop ohne PC startet: Knopf „Desktop-Symbol aufs Handy“. Er installiert bei Bedarf [Termux:Widget](https://f-droid.org/packages/com.termux.widget/) von F-Droid, legt das Startskript unter `~/.shortcuts/tasks/` ab (mit dem Debian-Logo als Bild) und erlaubt Termux, über anderen Apps einzublenden. Danach am Handy lange auf den Startbildschirm drücken, „Widgets“, „Termux:Widget“, das Widget „Termux shortcut“ hinziehen und den Eintrag „Debian-Desktop“ wählen.
7. Optional eine Anmeldemaske: `linux-desktop/handy-anmeldung.py`, `linux-desktop/handy-sitzung` und `linux-desktop/handy-groesse` nach `/usr/local/bin/` in Debian kopieren (ausführbar) und dort `apt install python3-tk pamtester sudo`. Beim ersten Start legt man in der Maske ein Konto mit Passwort an. Abmelden führt zurück zur Maske, „Herunterfahren“ beendet den Desktop. Für das Passwort hat die Maske ein Nummernfeld zum Antippen. Wer das Passwort schon eingetragen haben möchte, legt es in Debian in `/etc/handy-anmeldung-passwort` ab (`chmod 600`). Dann schützt die Maske allerdings nicht mehr. Beim ersten Anmelden eines Kontos vergrößert `handy-groesse` Schrift, Leisten, Symbole und Mauszeiger für das kleine Display. Danach bleiben eigene Änderungen erhalten, `handy-groesse --neu` setzt die Werte erneut. Ein Anmeldemanager wie LightDM läuft in proot nicht, weil er einen eigenen Grafikserver starten will.

## Startmenü-Eintrag (optional)

```sh
cat > ~/.local/share/applications/handy-steuerung.desktop <<EOF
[Desktop Entry]
Name=Handy-Steuerung (USB + Termux)
Exec=$PWD/starten.sh
Icon=phone
Terminal=false
Type=Application
Categories=Utility;
EOF
```

## Lizenz

MIT, siehe [LICENSE](LICENSE).
