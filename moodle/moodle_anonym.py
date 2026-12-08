#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Moodle-Abgaben anonymisieren
============================

Nimmt einen entpackten Moodle-Download einer Aufgabe, in dem pro Person ein
Ordner "Vorname Nachname_<id>_assignsubmission_..." liegt, und erzeugt:

  * Ordner student01, student02, ... (ohne echte Namen und ohne Moodle-ID)
  * Dateien nach Vorgabe benannt, z.B. PSP.pdf bzw. PSP_01.pdf, PSP_02.pdf ...
    (die Original-Endung bleibt erhalten, wenn sie von der Vorgabe abweicht)
  * eine CSV-Datei "student01;Vorname;Nachname" mit der Zuordnung

Standardmässig wird in einen NEUEN Zielordner kopiert; das Original bleibt
unverändert. Läuft komplett lokal, nur Python-Standardbibliothek.

Beispiel:
    python moodle_anonymisieren.py "C:\\Downloads\\Aufgabe1" --vorgabe PSP.pdf --dry-run
    python moodle_anonymisieren.py "C:\\Downloads\\Aufgabe1" --vorgabe PSP.pdf
"""

import argparse
import csv
import os
import random
import re
import shutil
import sys
import unicodedata
from pathlib import Path

# "Vorname Nachname_1234567_assignsubmission_file_" (Moodle-Standard)
MOODLE_ORDNER = re.compile(r"^(?P<name>.+?)_(?P<id>\d+)_(?P<rest>.*)$")


def nfc(text):
    """Unicode normalisieren (macOS liefert Umlaute zerlegt)."""
    return unicodedata.normalize("NFC", text)


def sortschluessel(text):
    """Sortierung ohne Gross-/Kleinschreibung und Akzente, aber stabil."""
    zerlegt = unicodedata.normalize("NFKD", text)
    ohne_akzente = "".join(z for z in zerlegt if not unicodedata.combining(z))
    return (ohne_akzente.casefold(), text)


def name_aufteilen(vollname, trennung):
    """Liefert (vorname, nachname).

    trennung = "letztes": letztes Wort ist der Nachname  (Anna Maria Muster)
    trennung = "erstes" : erstes Wort ist der Vorname    (Hans Müller Meier)
    """
    teile = vollname.split()
    if len(teile) == 1:
        return teile[0], ""
    if trennung == "erstes":
        return teile[0], " ".join(teile[1:])
    return " ".join(teile[:-1]), teile[-1]


def ordner_zerlegen(ordnername):
    """Liefert (vollname, moodle_id oder None) aus dem Ordnernamen."""
    m = MOODLE_ORDNER.match(ordnername)
    if m:
        return m.group("name").strip(), m.group("id")
    if "_" in ordnername:
        return ordnername.split("_", 1)[0].strip(), None
    return ordnername.strip(), None


def ist_versteckt(pfad):
    return pfad.name.startswith(".") or pfad.name in ("Thumbs.db", "desktop.ini")


def dateien_sammeln(ordner):
    """Alle Dateien (rekursiv) eines Abgabeordners, stabil sortiert."""
    dateien = []
    for wurzel, unterordner, namen in os.walk(ordner):
        unterordner[:] = sorted((u for u in unterordner if not u.startswith(".")),
                                key=sortschluessel)
        for n in namen:
            p = Path(wurzel) / n
            if not ist_versteckt(p):
                dateien.append(p)
    return sorted(dateien, key=lambda p: [sortschluessel(t) for t in p.relative_to(ordner).parts])


def neuer_dateiname(vorgabe_stamm, vorgabe_endung, original, nummer, stellen):
    endung = original.suffix  # Original-Endung bleibt (ohne Endung -> keine)
    # Endung der Vorgabe verwenden, wenn sie (bis auf Gross/Klein) gleich ist
    if vorgabe_endung and endung.lower() == vorgabe_endung.lower():
        endung = vorgabe_endung
    if nummer is None:
        return f"{vorgabe_stamm}{endung}"
    return f"{vorgabe_stamm}_{nummer:0{stellen}d}{endung}"


def plan_erstellen(quelle, args):
    """Ermittelt Personen, Platzhalter und alle Kopier-/Umbenennaktionen."""
    personen = {}      # schluessel -> {"name":..., "ordner":[...]}
    uebersprungen = []
    for eintrag in sorted(quelle.iterdir(), key=lambda p: sortschluessel(p.name)):
        if ist_versteckt(eintrag):
            continue
        if not eintrag.is_dir():
            uebersprungen.append(eintrag)
            continue
        vollname, moodle_id = ordner_zerlegen(nfc(eintrag.name))
        vollname = " ".join(vollname.split())
        # Ältere Moodle-Versionen erzeugen pro Abgabetyp (file/onlinetext)
        # einen eigenen Ordner: gleiche Person -> gleicher Platzhalter.
        schluessel = (vollname, moodle_id)
        personen.setdefault(schluessel, {"name": vollname, "ordner": []})
        personen[schluessel]["ordner"].append(eintrag)

    reihenfolge = sorted(personen, key=lambda k: (sortschluessel(k[0]), k[1] or ""))
    if args.mischen is not None:
        random.Random(args.mischen).shuffle(reihenfolge)

    stellen_p = max(2, len(str(len(reihenfolge))))
    vorgabe = Path(args.vorgabe)
    vorgabe_stamm, vorgabe_endung = vorgabe.stem, vorgabe.suffix

    zuordnung, aktionen, leere = [], [], []
    for i, schluessel in enumerate(reihenfolge, start=1):
        person = personen[schluessel]
        platzhalter = f"{args.praefix}{i:0{stellen_p}d}"
        vorname, nachname = name_aufteilen(person["name"], args.trennung)
        zuordnung.append((platzhalter, vorname, nachname, person))

        dateien = []
        for ordner in person["ordner"]:
            dateien.extend((ordner, d) for d in dateien_sammeln(ordner))
        if not dateien:
            leere.append(platzhalter)
        stellen_d = max(2, len(str(len(dateien))))
        for n, (ordner, datei) in enumerate(dateien, start=1):
            nummer = None if len(dateien) == 1 else n
            ziel_name = neuer_dateiname(vorgabe_stamm, vorgabe_endung, datei, nummer, stellen_d)
            if args.unterordner_behalten:
                rel_ordner = datei.parent.relative_to(ordner)
            else:
                rel_ordner = Path()
            aktionen.append((datei, Path(platzhalter) / rel_ordner / ziel_name))
    return zuordnung, aktionen, uebersprungen, leere


def namen_pruefen(zuordnung, aktionen):
    """Sicherheitsnetz: kommt ein Namensteil (>= 3 Zeichen) noch in einem Zielpfad vor?"""
    teile = set()
    for _, vorname, nachname, _ in zuordnung:
        for t in (vorname + " " + nachname).split():
            if len(t) >= 3:
                teile.add(t.casefold())
    treffer = []
    for _, ziel in aktionen:
        pfad = nfc(str(ziel)).casefold()
        for t in teile:
            if re.search(r"(?<![^\W\d_])" + re.escape(t) + r"(?![^\W\d_])", pfad):
                treffer.append((ziel, t))
    return treffer


def main():
    parser = argparse.ArgumentParser(
        description="Anonymisiert einen Moodle-Download (Ordner pro Person).")
    parser.add_argument("quelle", help="Entpackter Moodle-Download-Ordner")
    parser.add_argument("--vorgabe", required=True,
                        help="Dateiname-Vorgabe, z.B. PSP.pdf")
    parser.add_argument("--ziel",
                        help="Zielordner (Standard: <quelle>_anonym). Muss leer sein oder nicht existieren.")
    parser.add_argument("--csv",
                        help="Pfad der Zuordnungs-CSV (Standard: <quelle>_zuordnung.csv, NICHT im Zielordner)")
    parser.add_argument("--praefix", default="student", help="Platzhalter-Präfix (Standard: student)")
    parser.add_argument("--trennung", choices=["letztes", "erstes"], default="letztes",
                        help="Bei mehr als zwei Wörtern: 'letztes' = letztes Wort ist Nachname (Standard), "
                             "'erstes' = erstes Wort ist Vorname")
    parser.add_argument("--mischen", type=int, metavar="SEED", nargs="?", const=-1, default=None,
                        help="Platzhalter in zufälliger statt alphabetischer Reihenfolge vergeben "
                             "(mit Zahl als Seed reproduzierbar)")
    parser.add_argument("--unterordner-behalten", action="store_true",
                        help="Unterordner innerhalb einer Abgabe beibehalten (Standard: alle Dateien flach "
                             "in den Personenordner). Achtung: Unterordnernamen werden nicht verändert.")
    parser.add_argument("--csv-kopfzeile", action="store_true",
                        help="Kopfzeile 'platzhalter;vorname;nachname' in die CSV schreiben")
    parser.add_argument("--dry-run", action="store_true",
                        help="Nur anzeigen, was passieren würde; nichts schreiben")
    args = parser.parse_args()

    # "--mischen" ohne Zahl -> zufälliger Seed
    if args.mischen == -1:
        args.mischen = random.SystemRandom().randrange(1, 10**9)

    quelle = Path(args.quelle).expanduser().resolve()
    if not quelle.is_dir():
        sys.exit(f"Fehler: Quellordner nicht gefunden: {quelle}")
    if not Path(args.vorgabe).stem or Path(args.vorgabe).name != args.vorgabe:
        sys.exit("Fehler: --vorgabe muss ein reiner Dateiname sein, z.B. PSP.pdf")

    ziel = Path(args.ziel).expanduser().resolve() if args.ziel else quelle.with_name(quelle.name + "_anonym")
    csv_pfad = Path(args.csv).expanduser().resolve() if args.csv else quelle.with_name(quelle.name + "_zuordnung.csv")

    if ziel == quelle or quelle in ziel.parents:
        sys.exit("Fehler: Der Zielordner darf nicht im Quellordner liegen.")
    if ziel.exists() and any(ziel.iterdir()):
        sys.exit(f"Fehler: Zielordner existiert und ist nicht leer: {ziel}")
    if csv_pfad.exists():
        sys.exit(f"Fehler: CSV existiert bereits (wird nicht überschrieben): {csv_pfad}")
    if ziel in csv_pfad.parents:
        print("WARNUNG: Die CSV liegt im Zielordner – beim Weitergeben nicht vergessen, sie zu entfernen!")

    zuordnung, aktionen, uebersprungen, leere = plan_erstellen(quelle, args)
    if not zuordnung:
        sys.exit("Fehler: Keine Abgabeordner gefunden.")

    print(f"Quelle : {quelle}")
    print(f"Ziel   : {ziel}")
    print(f"CSV    : {csv_pfad}")
    print(f"Personen: {len(zuordnung)}, Dateien: {len(aktionen)}")
    if args.mischen is not None:
        print(f"Reihenfolge zufällig (Seed {args.mischen})")
    print()
    for platzhalter, vorname, nachname, person in zuordnung:
        ordner = ", ".join(o.name for o in person["ordner"])
        print(f"{platzhalter}: {vorname} | {nachname}   <- {ordner}")
    print()
    for quell_datei, ziel_rel in aktionen:
        print(f"  {quell_datei.relative_to(quelle)}  ->  {ziel_rel}")

    for p in uebersprungen:
        print(f"WARNUNG: Datei auf oberster Ebene wird NICHT übernommen: {p.name}")
    for p in leere:
        print(f"HINWEIS: {p} hat keine Dateien (leerer Ordner wird trotzdem angelegt).")
    for ziel_rel, teil in namen_pruefen(zuordnung, aktionen):
        print(f"WARNUNG: Zielpfad enthält evtl. noch einen Namensteil '{teil}': {ziel_rel}")

    if args.dry_run:
        print("\nDry-run: Es wurde nichts geschrieben.")
        return

    # Doppelte Zielpfade wären ein Programmfehler -> abbrechen statt überschreiben
    ziele = [z for _, z in aktionen]
    if len(ziele) != len(set(str(z).casefold() for z in ziele)):
        sys.exit("Fehler: Doppelte Zieldateinamen ermittelt – Abbruch, nichts geschrieben.")

    ziel.mkdir(parents=True, exist_ok=True)
    for platzhalter, *_ in zuordnung:
        (ziel / platzhalter).mkdir(exist_ok=True)
    for quell_datei, ziel_rel in aktionen:
        z = ziel / ziel_rel
        z.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(quell_datei, z)

    csv_pfad.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig, damit Excel Umlaute korrekt anzeigt
    with open(csv_pfad, "x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if args.csv_kopfzeile:
            w.writerow(["platzhalter", "vorname", "nachname"])
        for platzhalter, vorname, nachname, _ in zuordnung:
            w.writerow([platzhalter, vorname, nachname])

    print(f"\nFertig: {len(aktionen)} Dateien nach {ziel} kopiert.")
    print(f"Zuordnung: {csv_pfad}  (vertraulich – nicht mit den Abgaben weitergeben)")


if __name__ == "__main__":
    main()
