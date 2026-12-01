#!/usr/bin/env python3
"""Anmeldemaske für den Linux-Desktop in Termux:X11.

Läuft in der proot-distro-Umgebung (zum Beispiel Debian) auf dem vorhandenen
X-Display. Gibt den angemeldeten Benutzernamen auf stdout aus.

Rückgabewerte: 0 = anmelden, 2 = herunterfahren, sonst = Maske neu zeigen.
Beim ersten Start ohne Benutzerkonto legt man hier ein Konto mit Passwort an.
"""

import datetime
import os
import pwd
import re
import shutil
import subprocess
import sys
import tkinter as tk

HINTERGRUND = "#16171a"
KARTE = "#1e1f22"
FELD = "#2b2d31"
RAND = "#45484f"
TEXT = "#e6e6e6"
LEISE = "#a0a4ab"
AKZENT = "#4f8cff"
AKZENT_HELL = "#6aa0ff"
FEHLER = "#f85149"
GUT = "#3fb950"

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag",
              "Sonntag"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]


def anmeldbare_benutzer() -> list[str]:
    """Benutzer mit gesetztem Passwort (normale Konten und root)."""
    try:
        with open("/etc/shadow", encoding="utf-8") as datei:
            schatten = {z.split(":")[0]: z.split(":")[1] for z in datei if ":" in z}
    except OSError:
        schatten = {}
    namen = []
    for eintrag in pwd.getpwall():
        if eintrag.pw_name.startswith("aid_"):     # Android-Konten von proot-distro
            continue
        if eintrag.pw_uid == 0 or 1000 <= eintrag.pw_uid < 60000:
            passwort = schatten.get(eintrag.pw_name, "")
            if passwort and passwort[0] not in "*!":
                namen.append(eintrag.pw_name)
    return sorted(namen, key=lambda n: (n == "root", n))


def passwort_stimmt(name: str, passwort: str) -> bool:
    """Prüft das Passwort über PAM (Dienst login)."""
    erg = subprocess.run(["pamtester", "login", name, "authenticate"],
                         input=passwort + "\n", text=True, capture_output=True)
    return erg.returncode == 0


HINTERGRUNDBILD = "/usr/share/images/desktop-base/default"

# Optional: Passwort, das die Maske schon ins Feld einträgt (nur am Handy anlegen,
# nie ins Projekt). Wer das Handy entsperren kann, kommt damit ohne Eingabe hinein.
VORAUSGEFUELLT = "/etc/handy-anmeldung-passwort"


def passwort_vorgabe() -> str:
    try:
        with open(VORAUSGEFUELLT, encoding="utf-8") as datei:
            return datei.read().strip()
    except OSError:
        return ""


def hintergrund_eintragen(heim: str) -> None:
    """Trägt das Debian-Hintergrundbild fest ein (leere Einträge ergeben Schwarz)."""
    if not os.path.exists(HINTERGRUNDBILD):
        return
    monitor = "".join(
        f'''      <property name="{m}" type="empty">
        <property name="last-image" type="string" value="{HINTERGRUNDBILD}"/>
        <property name="image-style" type="int" value="5"/>
        <property name="workspace0" type="empty">
          <property name="last-image" type="string" value="{HINTERGRUNDBILD}"/>
          <property name="image-style" type="int" value="5"/>
        </property>
      </property>
''' for m in ("monitor0", "monitor1"))
    ordner = os.path.join(heim, ".config/xfce4/xfconf/xfce-perchannel-xml")
    os.makedirs(ordner, exist_ok=True)
    with open(os.path.join(ordner, "xfce4-desktop.xml"), "w", encoding="utf-8") as datei:
        datei.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<channel name="xfce4-desktop" version="1.0">\n'
                    '  <property name="backdrop" type="empty">\n'
                    '    <property name="screen0" type="empty">\n' + monitor +
                    '    </property>\n  </property>\n</channel>\n')


def konto_anlegen(name: str, passwort: str) -> str | None:
    """Legt ein Konto an, übernimmt die Desktop-Einstellungen von root. None = ok."""
    gruppen = ["sudo"] if subprocess.run(["getent", "group", "sudo"],
                                         capture_output=True).returncode == 0 else []
    befehl = ["useradd", "-m", "-s", "/bin/bash"] + (["-G", ",".join(gruppen)]
                                                     if gruppen else []) + [name]
    erg = subprocess.run(befehl, capture_output=True, text=True)
    if erg.returncode != 0:
        return erg.stderr.strip() or "Konto konnte nicht angelegt werden."
    erg = subprocess.run(["chpasswd"], input=f"{name}:{passwort}\n", text=True,
                         capture_output=True)
    if erg.returncode != 0:
        return erg.stderr.strip() or "Passwort konnte nicht gesetzt werden."
    heim = pwd.getpwnam(name).pw_dir
    for teil in (".config/xfce4", ".config/gtk-3.0"):
        quelle = os.path.join("/root", teil)
        if os.path.isdir(quelle):
            ziel = os.path.join(heim, teil)
            shutil.copytree(quelle, ziel, dirs_exist_ok=True)
    hintergrund_eintragen(heim)
    subprocess.run(["chown", "-R", f"{name}:{name}", heim], capture_output=True)
    return None


class Anmeldemaske(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.ergebnis = 1
        self.title("Anmeldung")
        self.configure(bg=HINTERGRUND)
        self.groesse = (0, 0)
        self.benutzer = anmeldbare_benutzer()
        self._groesse_pruefen()
        self._uhr_takt()

    # ---------- Größe und Aufbau ----------
    def _bildschirm(self) -> tuple[int, int]:
        """Aktuelle Größe des X-Bildschirms. Ändert sich beim Drehen des Handys."""
        try:
            aus = subprocess.run(["xrandr", "--current"], capture_output=True, text=True,
                                 timeout=3).stdout
            treffer = re.search(r"current (\d+) x (\d+)", aus)
            if treffer:
                return int(treffer.group(1)), int(treffer.group(2))
        except (OSError, subprocess.SubprocessError):
            pass
        return self.winfo_screenwidth(), self.winfo_screenheight()

    def _groesse_pruefen(self) -> None:
        # Ohne Fenstermanager passt sich ein Vollbildfenster nicht von selbst an
        neu = self._bildschirm()
        if neu != self.groesse:
            self.groesse = neu
            self._aufbauen()
        self.after(1000, self._groesse_pruefen)

    def _aufbauen(self, schrift: int | None = None) -> None:
        breite, hoehe = self.groesse
        self.geometry(f"{breite}x{hoehe}+0+0")
        for kind in self.winfo_children():
            kind.destroy()
        self.unbind("<Return>")
        quer = breite > hoehe * 1.15
        # Grundgröße der Schrift in Pixeln, im Querformat nach der Höhe begrenzt
        self.e = schrift or max(9, min(min(breite, hoehe) // 26, hoehe // 30))
        self.option_add("*Font", ("DejaVu Sans", -self.e))

        unten = tk.Frame(self, bg=HINTERGRUND)
        unten.pack(side="bottom", fill="x", pady=self.e // 2, padx=self.e)
        tk.Label(unten, text="Tastatur: Tastatursymbol unten links", bg=HINTERGRUND,
                 fg=LEISE, font=("DejaVu Sans", -int(self.e * 0.8)),
                 wraplength=breite // 2).pack(side="left", anchor="s")
        self._knopf(unten, "Herunterfahren", self.herunterfahren, akzent=False).pack(
            side="right")

        haupt = tk.Frame(self, bg=HINTERGRUND)
        haupt.pack(fill="both", expand=True)
        links = tk.Frame(haupt, bg=HINTERGRUND)
        rechts = tk.Frame(haupt, bg=HINTERGRUND)
        if quer:
            links.pack(side="left", fill="both", expand=True)
            rechts.pack(side="left", fill="both", expand=True)
        else:
            links.pack(fill="x", pady=(int(self.e * 1.5), 0))
            rechts.pack(fill="both", expand=True)
        uhrblock = tk.Frame(links, bg=HINTERGRUND)
        uhrblock.pack(expand=quer)
        self.uhr = tk.Label(uhrblock, bg=HINTERGRUND, fg=TEXT,
                            font=("DejaVu Sans", -int(self.e * 3.4), "bold"))
        self.uhr.pack()
        self.datum = tk.Label(uhrblock, bg=HINTERGRUND, fg=LEISE,
                              font=("DejaVu Sans", -int(self.e * 1.1)))
        self.datum.pack()

        self.karte = tk.Frame(rechts, bg=KARTE, highlightthickness=1,
                              highlightbackground=RAND, padx=int(self.e * 1.5),
                              pady=int(self.e * 1.5))
        self.karte.pack(expand=True, padx=self.e, pady=self.e)
        if self.benutzer:
            self.anmelden_zeigen()
        else:
            self.anlegen_zeigen()
        self._uhr_zeigen()
        # Passt der Inhalt nicht auf den Bildschirm, Schrift verkleinern und neu aufbauen
        self.update_idletasks()
        inhalt = (self.karte.winfo_reqheight() + 2 * self.e if quer else
                  links.winfo_reqheight() + self.karte.winfo_reqheight() + 4 * self.e)
        if inhalt + unten.winfo_reqheight() > hoehe and self.e > 9:
            self._aufbauen(self.e - 1)

    # ---------- Bausteine ----------
    def _knopf(self, eltern, text, befehl, akzent=True) -> tk.Button:
        return tk.Button(eltern, text=text, command=befehl, relief="flat", bd=0,
                         bg=AKZENT if akzent else FELD, fg="#ffffff" if akzent else TEXT,
                         activebackground=AKZENT_HELL if akzent else RAND,
                         activeforeground="#ffffff", padx=self.e, pady=int(self.e * 0.5),
                         cursor="hand2", highlightthickness=0)

    def _feld(self, eltern, verdeckt=False) -> tk.Entry:
        return tk.Entry(eltern, show="•" if verdeckt else "", bg=FELD, fg=TEXT,
                        insertbackground=TEXT, relief="flat", highlightthickness=2,
                        highlightbackground=RAND, highlightcolor=AKZENT, width=18,
                        font=("DejaVu Sans", -int(self.e * 1.2)))

    def _beschriftung(self, eltern, text, farbe=LEISE, groesse=0.9) -> tk.Label:
        return tk.Label(eltern, text=text, bg=KARTE, fg=farbe, anchor="w", justify="left",
                        font=("DejaVu Sans", -int(self.e * groesse)))

    def _leeren(self) -> None:
        for kind in self.karte.winfo_children():
            kind.destroy()
        self.unbind("<Return>")

    def _uhr_zeigen(self) -> None:
        jetzt = datetime.datetime.now()
        self.uhr.configure(text=jetzt.strftime("%H:%M"))
        self.datum.configure(text=f"{WOCHENTAGE[jetzt.weekday()]}, {jetzt.day}. "
                                  f"{MONATE[jetzt.month - 1]} {jetzt.year}")

    def _uhr_takt(self) -> None:
        self._uhr_zeigen()
        self.after(1000, self._uhr_takt)

    # ---------- Anmelden ----------
    def anmelden_zeigen(self) -> None:
        self._leeren()
        tk.Label(self.karte, text="Anmelden", bg=KARTE, fg=TEXT,
                 font=("DejaVu Sans", -int(self.e * 1.5), "bold")).pack(anchor="w")
        self.gewaehlt = tk.StringVar(value=self.benutzer[0])
        if len(self.benutzer) > 1:
            self._beschriftung(self.karte, "Benutzer").pack(anchor="w", pady=(self.e, 2))
            for name in self.benutzer:
                tk.Radiobutton(self.karte, text=name, value=name, variable=self.gewaehlt,
                               indicatoron=False, bg=FELD, fg=TEXT, selectcolor=AKZENT,
                               activebackground=RAND, relief="flat", bd=0,
                               padx=self.e, pady=int(self.e * 0.4),
                               command=lambda: self.passwort.focus_set()).pack(
                    fill="x", pady=2)
        else:
            tk.Label(self.karte, text=self.benutzer[0], bg=KARTE, fg=AKZENT_HELL,
                     font=("DejaVu Sans", -int(self.e * 1.3))).pack(anchor="w",
                                                                    pady=(self.e, 0))
        self._beschriftung(self.karte, "Passwort").pack(anchor="w", pady=(self.e, 2))
        self.passwort = self._feld(self.karte, verdeckt=True)
        self.passwort.pack(fill="x", ipady=int(self.e * 0.3))
        self.passwort.insert(0, passwort_vorgabe())
        self.meldung = self._beschriftung(self.karte, "", FEHLER)
        self.meldung.pack(anchor="w", pady=(int(self.e * 0.5), 0))
        self._nummernfeld(self.karte, self.passwort).pack(fill="x", pady=(self.e // 4, 0))
        self._knopf(self.karte, "Anmelden", self.anmelden).pack(fill="x",
                                                                pady=(self.e // 2, 0))
        self.bind("<Return>", lambda _e: self.anmelden())
        self.after(300, self.passwort.focus_force)

    def _nummernfeld(self, eltern, feld: tk.Entry) -> tk.Frame:
        """Ziffernblock zum Antippen, schreibt in das Passwortfeld."""
        block = tk.Frame(eltern, bg=KARTE)

        def tippen(zeichen: str) -> None:
            if zeichen == "⌫":
                laenge = len(feld.get())
                if laenge:
                    feld.delete(laenge - 1, "end")
            elif zeichen == "C":
                feld.delete(0, "end")
            else:
                feld.insert("end", zeichen)
            feld.focus_set()
            feld.icursor("end")

        tasten = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "⌫")
        for nummer, zeichen in enumerate(tasten):
            knopf = self._knopf(block, zeichen, lambda z=zeichen: tippen(z), akzent=False)
            knopf.configure(font=("DejaVu Sans", -int(self.e * 1.2)),
                            pady=int(self.e * 0.25))
            knopf.grid(row=nummer // 3, column=nummer % 3, sticky="nsew", padx=2, pady=2)
        for spalte in range(3):
            block.columnconfigure(spalte, weight=1, uniform="ziffer")
        return block

    def anmelden(self) -> None:
        name, passwort = self.gewaehlt.get(), self.passwort.get()
        if not passwort:
            self.meldung.configure(text="Bitte das Passwort eingeben.")
            return
        self.meldung.configure(text="Prüfe ...", fg=LEISE)
        self.update_idletasks()
        if passwort_stimmt(name, passwort):
            print(name, flush=True)
            self.ergebnis = 0
            self.destroy()
        else:
            self.meldung.configure(text="Passwort falsch.", fg=FEHLER)
            self.passwort.delete(0, "end")
            self.passwort.focus_force()

    # ---------- Erstes Konto anlegen ----------
    def anlegen_zeigen(self) -> None:
        self._leeren()
        tk.Label(self.karte, text="Benutzerkonto anlegen", bg=KARTE, fg=TEXT,
                 font=("DejaVu Sans", -int(self.e * 1.5), "bold")).pack(anchor="w")
        self._beschriftung(self.karte, "Es gibt noch kein Konto mit Passwort.\n"
                                       "Lege jetzt eins für die Anmeldung an.").pack(
            anchor="w", pady=(4, self.e))
        felder = {}
        for schluessel, text, verdeckt in (("name", "Benutzername (klein, ohne Leerzeichen)",
                                            False),
                                           ("pw1", "Passwort", True),
                                           ("pw2", "Passwort wiederholen", True)):
            self._beschriftung(self.karte, text).pack(anchor="w", pady=(int(self.e * 0.6), 2))
            felder[schluessel] = self._feld(self.karte, verdeckt)
            felder[schluessel].pack(fill="x", ipady=int(self.e * 0.3))
        self.meldung = self._beschriftung(self.karte, "", FEHLER)
        self.meldung.pack(anchor="w", pady=(int(self.e * 0.5), 0))
        self.felder = felder
        self._knopf(self.karte, "Konto anlegen", self.anlegen).pack(fill="x",
                                                                    pady=(self.e // 2, 0))
        self.bind("<Return>", lambda _e: self.anlegen())
        self.after(300, felder["name"].focus_force)

    def anlegen(self) -> None:
        name = self.felder["name"].get().strip()
        pw1, pw2 = self.felder["pw1"].get(), self.felder["pw2"].get()
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", name):
            self.meldung.configure(text="Name: Kleinbuchstaben, Ziffern, - oder _.")
            return
        if name in ("root",) or name in [p.pw_name for p in pwd.getpwall()]:
            self.meldung.configure(text="Diesen Namen gibt es schon.")
            return
        if len(pw1) < 4:
            self.meldung.configure(text="Das Passwort braucht mindestens 4 Zeichen.")
            return
        if pw1 != pw2:
            self.meldung.configure(text="Die Passwörter stimmen nicht überein.")
            return
        self.meldung.configure(text="Lege das Konto an ...", fg=LEISE)
        self.update_idletasks()
        fehler = konto_anlegen(name, pw1)
        if fehler:
            self.meldung.configure(text=fehler, fg=FEHLER)
            return
        self.benutzer = anmeldbare_benutzer()
        self.anmelden_zeigen()
        self.meldung.configure(text=f"Konto „{name}“ angelegt. Jetzt anmelden.", fg=GUT)

    # ---------- Herunterfahren ----------
    def herunterfahren(self) -> None:
        self.ergebnis = 2
        self.destroy()


def main() -> None:
    if os.geteuid() != 0:
        print("Die Anmeldemaske muss als root laufen.", file=sys.stderr)
        sys.exit(3)
    maske = Anmeldemaske()
    maske.mainloop()
    sys.exit(maske.ergebnis)


if __name__ == "__main__":
    main()
