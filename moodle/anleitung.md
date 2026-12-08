# Moodle-Abgaben anonymisieren – Anleitung

Das Skript `moodle_anonymisieren.py` läuft komplett lokal (Python 3.8+, nur Standardbibliothek, keine KI, kein Internet).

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
Aufgabe1_zuordnung.csv      <- student01;Anna Maria;Zürcher
                               student02;Hans;Muster
```

- Ordner heissen nur noch `student01`, `student02`, … (Name **und** Moodle-ID werden entfernt).
- Dateien werden nach der Vorgabe benannt. Bei mehreren Dateien gibt es eine Laufnummer (`PSP_01`, `PSP_02`, …). Die Endung der Originaldatei bleibt erhalten (aus einer `.docx` wird `PSP_02.docx`, nicht `.pdf`).
- Die CSV liegt **neben** dem Zielordner, nicht darin, damit sie nicht aus Versehen mitgegeben wird. Sie ist UTF-8 und öffnet sich in Excel mit korrekten Umlauten.

## Benutzung

1. Moodle-ZIP entpacken (z.B. nach `C:\Abgaben\Aufgabe1`).
2. Zuerst einen Probelauf machen, der nichts schreibt:
   ```
   python moodle_anonymisieren.py "C:\Abgaben\Aufgabe1" --vorgabe PSP.pdf --dry-run
   ```
   Die Ausgabe zeigt für jede Person, wie der Name in Vorname/Nachname aufgeteilt wird, und für jede Datei den neuen Namen.
3. Wenn alles stimmt, ohne `--dry-run` nochmals ausführen.

Unter macOS/Linux heisst der Befehl meist `python3`.

## Optionen

| Option | Bedeutung |
|---|---|
| `--vorgabe PSP.pdf` | Dateiname-Vorgabe (Pflicht) |
| `--dry-run` | Nur anzeigen, nichts schreiben |
| `--ziel PFAD` | Zielordner (Standard: `<Quelle>_anonym`). Muss leer sein oder neu. |
| `--csv PFAD` | Pfad der Zuordnungs-CSV (Standard: `<Quelle>_zuordnung.csv`). Wird nie überschrieben. |
| `--trennung letztes` / `erstes` | Bei mehr als zwei Namensteilen: `letztes` (Standard) heisst, das letzte Wort ist der Nachname (`Anna Maria` / `Zürcher`); `erstes` heisst, das erste Wort ist der Vorname (`Hans` / `Müller Meier`). |
| `--mischen [SEED]` | Platzhalter in zufälliger statt alphabetischer Reihenfolge. Sonst lässt sich aus `student01` grob auf einen Namen mit „A“ schliessen. Mit einer Zahl (z.B. `--mischen 42`) ist die Reihenfolge reproduzierbar. |
| `--unterordner-behalten` | Unterordner innerhalb einer Abgabe beibehalten. Standard: alle Dateien landen flach im `studentXX`-Ordner. Unterordnernamen werden **nicht** umbenannt; enthalten sie einen Namen, erscheint eine Warnung. |
| `--praefix student` | Anderes Präfix für die Platzhalter |
| `--csv-kopfzeile` | Kopfzeile `platzhalter;vorname;nachname` in die CSV schreiben |

## Sicherheit und Sonderfälle

- **Keine Datenverluste:** Es wird nur kopiert. Das Skript bricht ab, wenn der Zielordner nicht leer ist oder die CSV schon existiert.
- **Gleiche Person, mehrere Ordner:** Ältere Moodle-Versionen erstellen pro Abgabetyp einen Ordner (`…_file_` und `…_onlinetext_`). Ordner mit gleichem Namen und gleicher Moodle-ID werden zu einem `studentXX` zusammengeführt.
- **Stabile Reihenfolge:** alphabetisch nach Name, ohne Rücksicht auf Gross/Klein und Akzente.
- **Ausgelassen:** versteckte Dateien (`.DS_Store`, `Thumbs.db`) und lose Dateien direkt im Download-Ordner (dafür gibt es eine Warnung).
- **Namensprüfung:** Am Schluss wird geprüft, ob in einem Zielpfad noch ein Namensteil (ab 3 Buchstaben) vorkommt. Wenn ja, erscheint eine Warnung.
- **Nicht abgedeckt:** Namen **im Inhalt** der Dateien (z.B. auf dem Titelblatt eines PDFs oder in den Dokument-Eigenschaften) werden nicht entfernt.
- Stimmt die Aufteilung in Vorname/Nachname bei einzelnen Personen nicht, kann die CSV einfach von Hand korrigiert werden. Die Platzhalter bleiben gleich.
