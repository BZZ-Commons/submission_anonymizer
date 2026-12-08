#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Anonymize Moodle submissions
============================

Takes an unpacked Moodle download of an assignment, in which each person has a
folder "Firstname Lastname_<id>_assignsubmission_...", and produces:

  * folders student01, student02, ... (without real names and without Moodle ID)
  * files named according to a template, e.g. PSP.pdf or PSP_01.pdf, PSP_02.pdf ...
    (the original extension is kept if it differs from the template)
  * a CSV file "student01;firstname;lastname" with the mapping

By default everything is copied into a NEW target folder; the original stays
unchanged. Runs entirely locally, Python standard library only.

Example:
    python moodle_anonym.py "C:\\Downloads\\Assignment1" --template PSP.pdf --dry-run
    python moodle_anonym.py "C:\\Downloads\\Assignment1" --template PSP.pdf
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

# "Firstname Lastname_1234567_assignsubmission_file_" (Moodle default)
MOODLE_FOLDER = re.compile(r"^(?P<name>.+?)_(?P<id>\d+)_(?P<rest>.*)$")


def nfc(text):
    """Normalize Unicode (macOS returns umlauts decomposed)."""
    return unicodedata.normalize("NFC", text)


def sort_key(text):
    """Sort ignoring case and accents, but stable."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return (without_accents.casefold(), text)


def split_name(full_name, split_mode):
    """Return (first_name, last_name).

    split_mode = "last":  last word is the last name   (Anna Maria Muster)
    split_mode = "first": first word is the first name (Hans Müller Meier)
    """
    parts = full_name.split()
    if len(parts) == 1:
        return parts[0], ""
    if split_mode == "first":
        return parts[0], " ".join(parts[1:])
    return " ".join(parts[:-1]), parts[-1]


def parse_folder_name(folder_name):
    """Return (full_name, moodle_id or None) from the folder name."""
    m = MOODLE_FOLDER.match(folder_name)
    if m:
        return m.group("name").strip(), m.group("id")
    if "_" in folder_name:
        return folder_name.split("_", 1)[0].strip(), None
    return folder_name.strip(), None


def is_hidden(path):
    return path.name.startswith(".") or path.name in ("Thumbs.db", "desktop.ini")


def collect_files(folder):
    """All files (recursively) of a submission folder, stably sorted."""
    files = []
    for root, subfolders, names in os.walk(folder):
        subfolders[:] = sorted((s for s in subfolders if not s.startswith(".")),
                               key=sort_key)
        for n in names:
            p = Path(root) / n
            if not is_hidden(p):
                files.append(p)
    return sorted(files, key=lambda p: [sort_key(t) for t in p.relative_to(folder).parts])


def new_file_name(template_stem, template_suffix, original, number, digits):
    suffix = original.suffix  # keep original extension (no extension -> none)
    # Use the template's extension if it is equal (ignoring case)
    if template_suffix and suffix.lower() == template_suffix.lower():
        suffix = template_suffix
    if number is None:
        return f"{template_stem}{suffix}"
    return f"{template_stem}_{number:0{digits}d}{suffix}"


def build_plan(source, args):
    """Determine persons, placeholders and all copy/rename actions."""
    persons = {}       # key -> {"name":..., "folders":[...]}
    skipped = []
    for entry in sorted(source.iterdir(), key=lambda p: sort_key(p.name)):
        if is_hidden(entry):
            continue
        if not entry.is_dir():
            skipped.append(entry)
            continue
        full_name, moodle_id = parse_folder_name(nfc(entry.name))
        full_name = " ".join(full_name.split())
        # Older Moodle versions create a separate folder per submission type
        # (file/onlinetext): same person -> same placeholder.
        key = (full_name, moodle_id)
        persons.setdefault(key, {"name": full_name, "folders": []})
        persons[key]["folders"].append(entry)

    order = sorted(persons, key=lambda k: (sort_key(k[0]), k[1] or ""))
    if args.shuffle is not None:
        random.Random(args.shuffle).shuffle(order)

    person_digits = max(2, len(str(len(order))))
    template = Path(args.template)
    template_stem, template_suffix = template.stem, template.suffix

    mapping, actions, empty = [], [], []
    for i, key in enumerate(order, start=1):
        person = persons[key]
        placeholder = f"{args.prefix}{i:0{person_digits}d}"
        first_name, last_name = split_name(person["name"], args.split)
        mapping.append((placeholder, first_name, last_name, person))

        files = []
        for folder in person["folders"]:
            files.extend((folder, f) for f in collect_files(folder))
        if not files:
            empty.append(placeholder)
        file_digits = max(2, len(str(len(files))))
        for n, (folder, file) in enumerate(files, start=1):
            number = None if len(files) == 1 else n
            target_name = new_file_name(template_stem, template_suffix, file, number, file_digits)
            if args.keep_subfolders:
                rel_folder = file.parent.relative_to(folder)
            else:
                rel_folder = Path()
            actions.append((file, Path(placeholder) / rel_folder / target_name))
    return mapping, actions, skipped, empty


def check_names(mapping, actions):
    """Safety net: does any name part (>= 3 characters) still appear in a target path?"""
    parts = set()
    for _, first_name, last_name, _ in mapping:
        for t in (first_name + " " + last_name).split():
            if len(t) >= 3:
                parts.add(t.casefold())
    hits = []
    for _, target in actions:
        path = nfc(str(target)).casefold()
        for t in parts:
            if re.search(r"(?<![^\W\d_])" + re.escape(t) + r"(?![^\W\d_])", path):
                hits.append((target, t))
    return hits


def name_variants(first_name, last_name):
    """Strings to remove from PDF text: full name, then single name parts (>= 3 characters)."""
    full = (first_name + " " + last_name).strip()
    variants = {full} if full else set()
    variants.update(t for t in full.split() if len(t) >= 3)
    # longest first, so "Anna Maria" is handled before "Anna"
    return sorted(variants, key=len, reverse=True)


def redact_pdf(src, dst, names):
    """Copy a PDF to dst, black out all occurrences of names, and wipe metadata.

    Returns (number_of_redactions, pages_without_text_layer).
    Requires PyMuPDF (pip install pymupdf).
    """
    import pymupdf  # PyMuPDF (optional dependency)

    count, no_text = 0, []
    with pymupdf.open(src) as doc:
        if doc.needs_pass:
            raise ValueError("PDF is password protected")
        for page in doc:
            found = False
            for name in names:
                # search_for ignores case; also try the decomposed (NFD) spelling
                for variant in {name, unicodedata.normalize("NFD", name)}:
                    for rect in page.search_for(variant):
                        page.add_redact_annot(rect, fill=(0, 0, 0))
                        count += 1
                        found = True
            if found:
                # text and vector graphics under the boxes are removed; images are left alone
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
            if not page.get_text().strip() and page.get_images():
                no_text.append(page.number + 1)
        doc.set_metadata({})          # author, title, creator, ...
        doc.del_xml_metadata()        # XMP metadata
        doc.save(dst, garbage=4, deflate=True, clean=True)
    return count, no_text


def pdf_text(path):
    import pymupdf  # PyMuPDF (optional dependency)
    with pymupdf.open(path) as doc:
        return "\n".join(page.get_text() for page in doc)


def main():
    parser = argparse.ArgumentParser(
        description="Anonymizes a Moodle download (one folder per person).")
    parser.add_argument("source", help="Unpacked Moodle download folder")
    parser.add_argument("--template", required=True,
                        help="File name template, e.g. PSP.pdf")
    parser.add_argument("--target",
                        help="Target folder (default: <source>_anonym). Must be empty or not exist.")
    parser.add_argument("--csv",
                        help="Path of the mapping CSV (default: <source>_mapping.csv, NOT in the target folder)")
    parser.add_argument("--prefix", default="student", help="Placeholder prefix (default: student)")
    parser.add_argument("--split", choices=["last", "first"], default="last",
                        help="For names with more than two words: 'last' = last word is the last name "
                             "(default), 'first' = first word is the first name")
    parser.add_argument("--shuffle", type=int, metavar="SEED", nargs="?", const=-1, default=None,
                        help="Assign placeholders in random instead of alphabetical order "
                             "(reproducible if a number is given as seed)")
    parser.add_argument("--keep-subfolders", action="store_true",
                        help="Keep subfolders within a submission (default: all files flat "
                             "in the person folder). Note: subfolder names are not modified.")
    parser.add_argument("--csv-header", action="store_true",
                        help="Write the header 'placeholder;firstname;lastname' to the CSV")
    parser.add_argument("--redact-pdf", action="store_true",
                        help="Also black out the person's name inside PDF files and remove PDF metadata "
                             "(requires PyMuPDF: pip install pymupdf)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Only show what would happen; write nothing")
    args = parser.parse_args()

    # "--shuffle" without a number -> random seed
    if args.shuffle == -1:
        args.shuffle = random.SystemRandom().randrange(1, 10**9)

    source = Path(args.source).expanduser().resolve()
    if not source.is_dir():
        sys.exit(f"Error: source folder not found: {source}")
    if not Path(args.template).stem or Path(args.template).name != args.template:
        sys.exit("Error: --template must be a plain file name, e.g. PSP.pdf")

    target = Path(args.target).expanduser().resolve() if args.target else source.with_name(source.name + "_anonym")
    csv_path = Path(args.csv).expanduser().resolve() if args.csv else source.with_name(source.name + "_mapping.csv")

    if target == source or source in target.parents:
        sys.exit("Error: the target folder must not be inside the source folder.")
    if target.exists() and any(target.iterdir()):
        sys.exit(f"Error: target folder exists and is not empty: {target}")
    if csv_path.exists():
        sys.exit(f"Error: CSV already exists (will not be overwritten): {csv_path}")
    if target in csv_path.parents:
        print("WARNING: The CSV is inside the target folder - remember to remove it before sharing!")

    if args.redact_pdf:
        try:
            import pymupdf  # PyMuPDF (optional dependency)
        except ImportError:
            sys.exit("Error: --redact-pdf requires PyMuPDF. Install it with: pip install pymupdf")

    mapping, actions, skipped, empty = build_plan(source, args)
    if not mapping:
        sys.exit("Error: no submission folders found.")

    print(f"Source : {source}")
    print(f"Target : {target}")
    print(f"CSV    : {csv_path}")
    print(f"Persons: {len(mapping)}, files: {len(actions)}")
    if args.shuffle is not None:
        print(f"Random order (seed {args.shuffle})")
    print()
    for placeholder, first_name, last_name, person in mapping:
        folders = ", ".join(f.name for f in person["folders"])
        print(f"{placeholder}: {first_name} | {last_name}   <- {folders}")
    print()
    for source_file, target_rel in actions:
        print(f"  {source_file.relative_to(source)}  ->  {target_rel}")

    for p in skipped:
        print(f"WARNING: top-level file will NOT be copied: {p.name}")
    for p in empty:
        print(f"NOTE: {p} has no files (empty folder is created anyway).")
    for target_rel, part in check_names(mapping, actions):
        print(f"WARNING: target path may still contain a name part '{part}': {target_rel}")

    if args.dry_run:
        print("\nDry run: nothing was written.")
        return

    # Duplicate target paths would be a program error -> abort instead of overwriting
    targets = [t for _, t in actions]
    if len(targets) != len(set(str(t).casefold() for t in targets)):
        sys.exit("Error: duplicate target file names detected - aborting, nothing written.")

    target.mkdir(parents=True, exist_ok=True)
    for placeholder, *_ in mapping:
        (target / placeholder).mkdir(exist_ok=True)
    names_of = {m[0]: name_variants(m[1], m[2]) for m in mapping}
    pdf_problems = []
    for source_file, target_rel in actions:
        t = target / target_rel
        t.parent.mkdir(parents=True, exist_ok=True)
        if args.redact_pdf and source_file.suffix.lower() == ".pdf":
            names = names_of[target_rel.parts[0]]
            try:
                count, no_text = redact_pdf(source_file, t, names)
                print(f"  PDF {target_rel}: {count} redaction(s)")
                if no_text:
                    pdf_problems.append(f"{target_rel}: pages {no_text} have no text layer "
                                        "(scanned?) - names in images are NOT removed")
                leftover = pdf_text(t).casefold()
                for n in names:
                    if n.casefold() in leftover:
                        pdf_problems.append(f"{target_rel}: '{n}' still found in text after redaction")
            except Exception as e:  # do not leave an unredacted PDF behind
                t.unlink(missing_ok=True)
                pdf_problems.append(f"{target_rel}: NOT copied, redaction failed ({e})")
        else:
            shutil.copy2(source_file, t)

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so that Excel displays umlauts correctly
    with open(csv_path, "x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if args.csv_header:
            w.writerow(["placeholder", "firstname", "lastname"])
        for placeholder, first_name, last_name, _ in mapping:
            w.writerow([placeholder, first_name, last_name])

    for problem in pdf_problems:
        print(f"WARNING (PDF): {problem}")
    print(f"\nDone: {len(actions)} files processed into {target}.")
    print(f"Mapping: {csv_path}  (confidential - do not share together with the submissions)")


if __name__ == "__main__":
    main()
