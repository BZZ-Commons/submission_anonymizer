# Moodle-Abgaben anonymisieren – Anleitung

Das Skript `moodle_anonym.py` läuft komplett lokal (Python 3.8+, nur Standardbibliothek, keine KI, kein Internet). Nur für `--redact-pdf` wird zusätzlich die Bibliothek PyMuPDF benötigt (siehe unten).

## Was es macht

Aus einem entpackten Moodle-Download wie

```
Aufgabe1/
  Hans Muster_1234567_assignsubmission_file_/PSP_Muster.pdf
  Anna Maria Zürcher_7654321_assignsubmission_file_/psp.pdf
  Anna Maria Zürcher_7654321_assignsubmission_file_/Anhang.docx
```

entsteht **eine Kopie** (das Original bleibt unverändert):

```
Aufgabe1_anonym/
  student01/PSP_01.pdf
  student01/PSP_02.docx
  student02/PSP.pdf
Aufgabe1_mapping.csv      <- student01;Anna Maria;Zürcher
                               student02;Hans;Muster
```

- Ordner heissen nur noch `student01`, `student02`, … (Name **und** Moodle-ID werden entfernt).
- Dateien werden nach der Vorgabe benannt. Bei mehreren Dateien gibt es eine Laufnummer (`PSP_01`, `PSP_02`, …). Die Endung der Originaldatei bleibt erhalten (aus einer `.docx` wird `PSP_02.docx`, nicht `.pdf`).
- Die CSV liegt **neben** dem Zielordner, nicht darin, damit sie nicht aus Versehen mitgegeben wird. Sie ist UTF-8 und öffnet sich in Excel mit korrekten Umlauten.

## Benutzung

1. Moodle-ZIP entpacken (z.B. nach `C:\Abgaben\Aufgabe1`).
2. Zuerst einen Probelauf machen, der nichts schreibt:
   ```
   python moodle_anonym.py "C:\Abgaben\Aufgabe1" --template PSP.pdf --dry-run
   ```
   Die Ausgabe zeigt für jede Person, wie der Name in Vorname/Nachname aufgeteilt wird, und für jede Datei den neuen Namen.
3. Wenn alles stimmt, ohne `--dry-run` nochmals ausführen.

Unter macOS/Linux heisst der Befehl meist `python3`.

## Optionen

| Option | Bedeutung |
|---|---|
| `--template PSP.pdf` | Dateiname-Vorgabe (Pflicht) |
| `--dry-run` | Nur anzeigen, nichts schreiben |
| `--target PFAD` | Zielordner (Standard: `<Quelle>_anonym`). Muss leer sein oder neu. |
| `--csv PFAD` | Pfad der Zuordnungs-CSV (Standard: `<Quelle>_mapping.csv`). Wird nie überschrieben. |
| `--split last` / `first` | Bei mehr als zwei Namensteilen: `last` (Standard) heisst, das letzte Wort ist der Nachname (`Anna Maria` / `Zürcher`); `first` heisst, das erste Wort ist der Vorname (`Hans` / `Müller Meier`). |
| `--shuffle [SEED]` | Platzhalter in zufälliger statt alphabetischer Reihenfolge. Sonst lässt sich aus `student01` grob auf einen Namen mit „A“ schliessen. Mit einer Zahl (z.B. `--shuffle 42`) ist die Reihenfolge reproduzierbar. |
| `--keep-subfolders` | Unterordner innerhalb einer Abgabe beibehalten. Standard: alle Dateien landen flach im `studentXX`-Ordner. Unterordnernamen werden **nicht** umbenannt; enthalten sie einen Namen, erscheint eine Warnung. |
| `--prefix student` | Anderes Präfix für die Platzhalter |
| `--csv-header` | Kopfzeile `placeholder;firstname;lastname` in die CSV schreiben |
| `--redact-pdf` | Namen auch **im Inhalt von PDF-Dateien** schwärzen und die PDF-Metadaten löschen (siehe nächster Abschnitt). Benötigt PyMuPDF. |

## Namen in PDF-Dateien entfernen (`--redact-pdf`)

Einmalig installieren:

```
pip install pymupdf
```

Danach:

```
python moodle_anonym.py "C:\Abgaben\Aufgabe1" --template PSP.pdf --redact-pdf
```

Für jede PDF-Datei passiert beim Kopieren Folgendes:

- Der vollständige Name der Person sowie jeder einzelne Namensteil (ab 3 Buchstaben) wird im Text **geschwärzt**. Der darunterliegende Text wird wirklich entfernt, er lässt sich also nicht mehr herauskopieren. Bilder bleiben unverändert.
- Die PDF-Metadaten (Autor, Titel, Ersteller, XMP) werden gelöscht.
- Danach wird der Text der neuen PDF nochmals nach den Namen durchsucht. Findet sich noch einer, erscheint eine Warnung.
- Lässt sich eine PDF nicht verarbeiten (z.B. passwortgeschützt), wird sie **nicht** kopiert, und es erscheint eine Warnung. Es landet also nie ein ungeschwärztes PDF im Zielordner.

Grenzen:

- **Gescannte PDFs / Namen in Bildern** werden nicht erkannt. Für Seiten mit Bildern, aber ohne Text, erscheint eine Warnung; diese Seiten müssen von Hand geprüft werden.
- Geschwärzt wird nur der Name **der jeweiligen Person**. Namen anderer Personen (z.B. bei Gruppenarbeiten) bleiben stehen.
- Ist ein Namensteil auch ein normales Wort, wird es überall geschwärzt.
- Namen mit Zeilenumbruch oder ungewöhnlichen Abständen werden eventuell nicht gefunden. Stichproben lohnen sich.
- Im Probelauf (`--dry-run`) werden keine PDFs verarbeitet.

** Empfehlung:** Instruiere deine Studenten, dass sie keine echten Namen in die Dokumente schreiben.

## Sicherheit und Sonderfälle

- **Keine Datenverluste:** Es wird nur kopiert. Das Skript bricht ab, wenn der Zielordner nicht leer ist oder die CSV schon existiert.
- **Gleiche Person, mehrere Ordner:** Ältere Moodle-Versionen erstellen pro Abgabetyp einen Ordner (`…_file_` und `…_onlinetext_`). Ordner mit gleichem Namen und gleicher Moodle-ID werden zu einem `studentXX` zusammengeführt.
- **Stabile Reihenfolge:** alphabetisch nach Name, ohne Rücksicht auf Gross/Klein und Akzente.
- **Ausgelassen:** versteckte Dateien (`.DS_Store`, `Thumbs.db`) und lose Dateien direkt im Download-Ordner (dafür gibt es eine Warnung).
- **Namensprüfung:** Am Schluss wird geprüft, ob in einem Zielpfad noch ein Namensteil (ab 3 Buchstaben) vorkommt. Wenn ja, erscheint eine Warnung.
- **Nicht abgedeckt:** Namen **im Inhalt** der Dateien (Titelblatt, Dokument-Eigenschaften) werden nur in PDFs mit `--redact-pdf` entfernt. Bei anderen Formaten (`.docx` usw.) bleiben sie erhalten.
- Stimmt die Aufteilung in Vorname/Nachname bei einzelnen Personen nicht, kann die CSV einfach von Hand korrigiert werden. Die Platzhalter bleiben gleich.
