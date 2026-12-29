"""Local media inventory, exact comparison, verified copy and audit. No source deletion."""
import argparse
import csv
import hashlib
import os
import re
import sys
import archive_actions
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path, PureWindowsPath, PurePosixPath

EXTENSIONS = set("jpg jpeg jpe jfif png webp heic heif avif gif bmp tif tiff dng raw cr2 cr3 nef arw raf rw2 orf mp4 mov m4v 3gp 3g2 avi mkv webm mts m2ts mpg mpeg wmv".split())
VIDEO = set("mp4 mov m4v 3gp 3g2 avi mkv webm mts m2ts mpg mpeg wmv".split())
MONTHS = "January February March April May June July August September October November December".split()

def digest(path):
    before = path.stat()
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise OSError("file changed while hashing")
    return h.hexdigest()

def write_csv(path, rows, fields):
    # Exclusive creation: never overwrite existing reports.
    with Path(path).open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

def scan_duplicates(roots):
    sizes = defaultdict(list)
    errors = []
    seen = set()
    for root in roots:
        issues = []
        for p, st in archive_actions.walk(root, "scan", issues, EXTENSIONS):
            key = os.path.normcase(str(p))
            if key in seen:
                continue
            seen.add(key)
            sizes[st[0]].append((p, st))
        errors.extend({"Path": r["Path"], "Error": r["Error"]} for r in issues)
    rows = []
    group = 0
    for size, paths in sizes.items():
        if len(paths) < 2:
            continue
        hashes = defaultdict(list)
        for p, st in paths:
            try:
                _, sha = archive_actions.checked_hash(p, digest, st)
                hashes[sha].append(p)
            except OSError as exc:
                errors.append({"Path": str(p), "Error": str(exc)})
        for sha, matches in hashes.items():
            if len(matches) < 2:
                continue
            group += 1
            for p in sorted(matches):
                rows.append(dict(GroupID=group, Copies=len(matches), Path=str(p), SizeBytes=size, SHA256=sha))
    return rows, errors, len(seen)

def valid_date(value):
    m = re.match(r"^(\d{4})[:-](\d{2})[:-](\d{2})(?:\D|$)", value or "")
    if m:
        try:
            d = datetime(*map(int, m.groups()))
            if 1900 <= d.year <= datetime.now().year + 1:
                return d
        except ValueError:
            pass
    return None

def date_from_row(row, allow_modified=False):
    name = row.get("FileName", "")
    ext = name.rsplit(".", 1)[-1].lower()
    order = ["DateTimeOriginal", "MediaCreateDate", "CreateDate"] if ext in VIDEO else ["DateTimeOriginal", "CreateDate"]
    for field in order:
        d = valid_date(row.get(field, ""))
        if d:
            return d, field, "capture metadata" if field == "DateTimeOriginal" else "metadata; verify if edited"
    m = re.search(r"(?<!\d)(20\d{2})[-_]?(\d{2})[-_]?(\d{2})(?!\d)", name)
    if m:
        d = valid_date("-".join(m.groups()))
        if d:
            return d, "Filename", "sharing date; not necessarily capture" if re.search(r"[-_]WA\d+", name, re.I) else "filename estimate"
    if allow_modified:
        d = valid_date(row.get("FileModifyDate", ""))
        if d:
            return d, "FileModifyDate", "low confidence; possible copy date"
    return None, "", "unknown"

def source_path(row):
    return row.get("SourceFile") or "/".join([row.get("Directory", ""), row.get("FileName", "")])

def components(path):
    return (PureWindowsPath(path).parts if "\\" in path or re.match(r"^[A-Za-z]:", path) else PurePosixPath(path).parts)

def classify(row, models):
    p = source_path(row)
    parts = [x.casefold() for x in components(p)[:-1]]
    model = row.get("Model", "").strip().casefold()
    # User-declared models are evidence, not proof of the photographer.
    if model and model in models:
        return "Camera", "declared camera model; verify shared files"
    if "camera" in parts and "dcim" in parts:
        return "Camera", "DCIM/Camera folder; probable origin"
    if any("whatsapp" in part or part == "wapp" for part in parts) or re.search(r"[-_]WA\d+", row.get("FileName", ""), re.I):
        return "Other", "WhatsApp path or filename"
    if any(x in parts for x in ("screenshots", "screen recordings")):
        return "Screenshots", "screenshot or screen-recording folder"
    if any(x in parts for x in ("download", "downloads", "telegram", "instagram", "snapchat")):
        return "Other", "non-camera folder"
    return "Review", "origin uncertain"

def plan_chronology(rows, models=(), allow_modified=False):
    plans = []
    for row in rows:
        path = source_path(row)
        name = row.get("FileName") or components(path)[-1]
        date, field, confidence = date_from_row(row, allow_modified)
        category, reason = classify(row, {x.strip().casefold() for x in models})
        if not date or category == "Review":
            folder = "Review"
        else:
            folder = f"{category}/{date.year}/{date.month:02d} - {MONTHS[date.month-1]}"
        # Unusual names are not valid destination names on all platforms.
        unsafe = bool(re.search(r'[<>:"/\\|?*\x00-\x1f]', name)) or not name or name in (".", "..") or name[-1:] in (" ", ".") or name.split(".")[0].upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
        dest = "" if unsafe else f"{folder}/{name}"
        plans.append(dict(SourcePath=path, Category=category, CategoryReason=reason,
                          Date=date.strftime("%Y-%m-%d") if date else "", DateSource=field, DateConfidence=confidence,
                          ProposedRelativePath=dest,
                          Status="REVIEW" if folder == "Review" or unsafe or field == "FileModifyDate" else "PROPOSED"))
    counts = Counter(p["ProposedRelativePath"].casefold() for p in plans if p["ProposedRelativePath"])
    for p in plans:
        if p["ProposedRelativePath"] and counts[p["ProposedRelativePath"].casefold()] > 1:
            p["Status"] = "COLLISION_REVIEW"
    return plans

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    dup = subs.add_parser("duplicates", help="Find identical media across selected folders")
    dup.add_argument("roots", nargs="+")
    dup.add_argument("--out", required=True)
    dup.add_argument("--errors", required=True)
    plan = subs.add_parser("chronology", help="Make a proposed folder mapping from ExifTool CSV")
    plan.add_argument("inventory")
    plan.add_argument("--model", action="append", default=[], help="A device model known to be yours, repeat as needed")
    plan.add_argument("--allow-modified", action="store_true", help="Include low-confidence filesystem dates for review")
    plan.add_argument("--out", required=True)
    archive_actions.add_commands(subs)
    args = parser.parse_args()
    if args.command in {"compare", "unique-plan", "copy-missing", "copy-unique", "copy-chronology", "audit"}:
        try:
            return archive_actions.dispatch(args, EXTENSIONS, digest, write_csv)
        except (OSError, ValueError) as exc:
            print(f"Blocked: {exc}", file=sys.stderr)
            return 2
    if args.command == "duplicates":
        if Path(args.out).exists() or Path(args.errors).exists() or Path(args.out).resolve() == Path(args.errors).resolve():
            parser.error("Choose two distinct new report filenames.")
        rows, errors, total = scan_duplicates(args.roots)
        write_csv(args.out, rows, ["GroupID","Copies","Path","SizeBytes","SHA256"])
        write_csv(args.errors, errors, ["Path","Error"])
        print(f"{total} candidate media paths; {len(rows)} matching occurrences; {len(errors)} scan errors.")
        return 2 if errors else 0
    with open(args.inventory, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "SourceFile" not in reader.fieldnames or "FileName" not in reader.fieldnames:
            parser.error("Expected ExifTool CSV containing SourceFile and FileName.")
        plans = plan_chronology(reader, args.model, args.allow_modified)
    write_csv(args.out, plans, ["SourcePath","Category","CategoryReason","Date","DateSource","DateConfidence","ProposedRelativePath","Status"])
    print(f"{len(plans)} rows: {dict(Counter(p['Status'] for p in plans))}. No media changed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
