"""Portable, copy-only extensions of the archive recovery workflow."""
import csv
import os
import re
import shutil
import stat
from collections import defaultdict
from pathlib import Path, PurePosixPath

# Windows reparse points, offline files and cloud recall placeholders.
UNSAFE_ATTRIBUTES = 0x400 | 0x1000 | 0x40000 | 0x400000
COMPARE_FIELDS = ["SourcePath", "RelativePath", "SizeBytes", "SHA256", "Status", "MatchPath"]
ISSUE_FIELDS = ["Side", "Path", "Error"]
JOURNAL_FIELDS = ["SourcePath", "DestinationPath", "SizeBytes", "SHA256", "Status", "Reason"]


def absolute(path):
    return Path(os.path.abspath(path))


def safe_stat(path):
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & UNSAFE_ATTRIBUTES:
        raise OSError("link, reparse point or offline placeholder")
    return st


def safe_directory(path):
    path = absolute(path)
    for p in [*reversed(path.parents), path]:
        if not stat.S_ISDIR(safe_stat(p).st_mode):
            raise OSError(f"not a regular directory: {p}")
    return path


def safe_file(path):
    path = absolute(path)
    safe_directory(path.parent)
    if not stat.S_ISREG(safe_stat(path).st_mode):
        raise OSError(f"not a regular file: {path}")
    return path


def snapshot(p):
    s = safe_stat(p)
    return s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino


def checked_hash(path, digest, expected=None):
    p = safe_file(path)
    before = snapshot(p)
    if expected is not None and before != expected:
        raise OSError("file changed since enumeration")
    h = digest(p)
    if snapshot(p) != before:
        raise OSError("file changed during hashing")
    return before[0], h


def walk(root, side, issues, extensions=None):
    root = safe_directory(root)
    def issue(p, e):
        issues.append({"Side": side, "Path": str(p), "Error": str(e)})
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=lambda e: issue(e.filename, e)):
        base = Path(directory)
        for name in list(dirs):
            p = base / name
            try:
                if not stat.S_ISDIR(safe_stat(p).st_mode):
                    raise OSError("not a regular directory")
            except OSError as e:
                dirs.remove(name)
                issue(p, e)
        for name in sorted(names):
            p = base / name
            if extensions is not None and p.suffix.lower().lstrip(".") not in extensions:
                continue
            try:
                if not stat.S_ISREG(safe_stat(p).st_mode):
                    raise OSError("not a regular file")
                yield p, snapshot(p)
            except OSError as e:
                issue(p, e)


def compare(source, archives, extensions, digest):
    source = safe_directory(source)
    archives = [safe_directory(p) for p in archives]
    if any(p == source or p.is_relative_to(source) or source.is_relative_to(p) for p in archives):
        raise ValueError("Source and archive roots must be disjoint")
    issues, rows = [], []
    sources = list(walk(source, "source", issues, extensions))
    wanted = {s[0] for _, s in sources}
    by_size = defaultdict(list)
    for root in archives:
        for p, s in walk(root, "archive", issues):
            if s[0] in wanted:
                by_size[s[0]].append((p, s))
    # Hash a target candidate at most once in this run.
    by_hash = defaultdict(dict)
    for size, candidates in by_size.items():
        for p, s in candidates:
            try:
                _, h = checked_hash(p, digest, s)
                by_hash[size].setdefault(h, (p, s))
            except OSError as e:
                issues.append({"Side": "archive", "Path": str(p), "Error": str(e)})
    for p, s in sources:
        row = dict(SourcePath=str(p), RelativePath=p.relative_to(source).as_posix(),
                   SizeBytes=s[0], SHA256="", Status="UNVERIFIED", MatchPath="")
        try:
            size, h = checked_hash(p, digest, s)
            row["SHA256"] = h
            match = by_hash[size].get(h)
            if match:
                ref, ref_snapshot = match
                if snapshot(safe_file(ref)) != ref_snapshot:
                    raise OSError("archive match changed during comparison")
                row.update(Status="MATCH", MatchPath=str(ref))
            else:
                row["Status"] = "MISSING"
        except OSError as e:
            issues.append({"Side": "source", "Path": str(p), "Error": str(e)})
        rows.append(row)
    if issues:
        for row in rows:
            if row["Status"] == "MISSING":
                row["Status"] = "UNVERIFIED"
    return rows, issues


def unique_plan(source, extensions, digest):
    source = safe_directory(source)
    issues, rows, representatives = [], [], {}
    files = sorted(walk(source, "source", issues, extensions), key=lambda item: str(item[0]).casefold())
    for p, st in files:
        row = dict(SourcePath=str(p), RelativePath=p.relative_to(source).as_posix(),
                   SizeBytes=st[0], SHA256="", Status="UNVERIFIED", MatchPath="")
        try:
            size, h = checked_hash(p, digest, st)
            row["SHA256"] = h
            key = (size, h)
            if key in representatives:
                row.update(Status="DUPLICATE_SOURCE", MatchPath=str(representatives[key]))
            else:
                representatives[key] = p
                row["Status"] = "KEEP"
        except OSError as e:
            issues.append({"Side": "source", "Path": str(p), "Error": str(e)})
        rows.append(row)
    if issues:
        for row in rows:
            if row["Status"] == "KEEP":
                row["Status"] = "UNVERIFIED"
    return rows, issues


def read_rows(path, required):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError("Report has missing columns: " + ", ".join(required))
        return list(reader)


def safe_relative(value):
    # Reject traversal, absolute paths and nonportable Windows names/streams.
    components = value.split("/")
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
                *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if any(not s or s in {".", ".."} or s[-1:] in {" ", "."}
           or re.search(r'[<>:"\\|?*\x00-\x1f]', s)
           or s.split(".")[0].upper() in reserved for s in components):
        raise ValueError(f"Unsafe destination relative path: {value!r}")
    return PurePosixPath(*components)


def prepare_copy(report, source, destination, kind):
    source = safe_directory(source)
    destination = absolute(destination)
    safe_directory(destination.parent)
    if os.path.lexists(destination) or destination == source or destination.is_relative_to(source):
        raise ValueError("Select a completely new destination outside the source root")
    if kind in ("missing", "unique"):
        rows = read_rows(report, COMPARE_FIELDS)
        selection = [(r, r["RelativePath"], r["SHA256"], int(r["SizeBytes"]))
                     for r in rows if r["Status"] == ("KEEP" if kind == "unique" else "MISSING")]
    else:
        rows = read_rows(report, ["SourcePath", "ProposedRelativePath", "Status"])
        selection = [(r, r["ProposedRelativePath"], None, None)
                     for r in rows if r["Status"] == "PROPOSED"]
    result, targets = [], set()
    for r, rel, expected, size in selection:
        p = absolute(r["SourcePath"])
        if not p.is_relative_to(source):
            raise ValueError(f"Source outside selected root: {p}")
        safe_file(p)
        dest_rel = safe_relative(rel)
        if kind in ("missing", "unique") and dest_rel != PurePosixPath(p.relative_to(source).as_posix()):
            raise ValueError("Comparison path mapping does not match the source")
        if expected is not None and (not re.fullmatch(r"[a-fA-F0-9]{64}", expected) or size < 0):
            raise ValueError("Invalid recorded size or SHA-256")
        key = str(dest_rel).casefold()
        if key == "_copy_journal.csv" or key.startswith("_copy_journal.csv/") or key in targets:
            raise ValueError(f"Conflicting destination: {dest_rel}")
        targets.add(key)
        result.append((p, destination.joinpath(*dest_rel.parts), expected, size))
    if any("/".join(k.split("/")[:i]) in targets for k in targets for i in range(1, len(k.split("/")))):
        raise ValueError("Destination file/directory collision")
    return destination, result


def perform_copy(destination, items, digest):
    destination.mkdir()  # must not exist; exclusive new output root
    failed = 0
    with (destination / "_copy_journal.csv").open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=JOURNAL_FIELDS)
        writer.writeheader()
        def log(row):
            writer.writerow(row)
            file.flush()
            os.fsync(file.fileno())
        for source, target, expected, expected_size in items:
            row = dict(SourcePath=str(source), DestinationPath=str(target), SizeBytes="", SHA256="",
                       Status="STARTED", Reason="")
            created = False
            try:
                size, h = checked_hash(source, digest)
                row.update(SizeBytes=size, SHA256=h)
                if expected is not None and (expected.lower() != h or expected_size != size):
                    raise OSError("source differs from scanned bytes")
                log(row)
                target.parent.mkdir(parents=True, exist_ok=True)
                safe_directory(target.parent)
                with source.open("rb") as src, target.open("xb") as dst:
                    created = True
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                    dst.flush()
                    os.fsync(dst.fileno())
                if checked_hash(target, digest) != (size, h) or checked_hash(source, digest) != (size, h):
                    raise OSError("source or destination failed post-copy verification")
                row["Status"] = "COPIED_VERIFIED"
            except (OSError, ValueError) as e:
                failed += 1
                row.update(Status="BLOCKED", Reason=str(e))
                # Do not delete even a partial output. Keep it for inspection; never mark it verified.
                if created:
                    row["Reason"] += "; unverified output left in destination"
            log(row)
    return failed


def audit(journal, digest):
    latest = {}
    for row in read_rows(journal, JOURNAL_FIELDS):
        latest[row["DestinationPath"]] = row
    if not latest:
        raise ValueError("No journal entries to audit")
    rows = []
    for row in latest.values():
        entry = dict(row)
        try:
            if row["Status"] != "COPIED_VERIFIED":
                raise OSError("operation did not complete successfully")
            size, h = checked_hash(row["DestinationPath"], digest)
            if size != int(row["SizeBytes"]) or h != row["SHA256"]:
                raise OSError("destination differs from recorded size or hash")
            entry.update(Status="AUDIT_PASS", Reason="")
        except (OSError, ValueError) as e:
            entry.update(Status="AUDIT_FAIL", Reason=str(e))
        rows.append(entry)
    return rows


def add_commands(subs):
    c = subs.add_parser("compare", help="Compare source media bytes with backup folders (read only)")
    c.add_argument("source")
    c.add_argument("archives", nargs="+")
    c.add_argument("--out", required=True)
    c.add_argument("--errors", required=True)
    c = subs.add_parser("unique-plan", help="Plan a deduplicated copy, preserving source files")
    c.add_argument("source")
    c.add_argument("--out", required=True)
    c.add_argument("--errors", required=True)
    for name in ("copy-missing", "copy-chronology", "copy-unique"):
        c = subs.add_parser(name, help="Preview or create verified copies; never move/delete source files")
        c.add_argument("report")
        c.add_argument("--source", required=True)
        c.add_argument("--destination", required=True)
        c.add_argument("--apply", action="store_true", help="Actually copy; otherwise preview only")
    c = subs.add_parser("audit", help="Re-hash completed copies from their journal")
    c.add_argument("journal")
    c.add_argument("--out", required=True)


def dispatch(args, extensions, digest, write_csv):
    if args.command in ("compare", "unique-plan"):
        if absolute(args.out) == absolute(args.errors) or any(os.path.lexists(p) for p in (args.out, args.errors)):
            raise ValueError("Choose distinct new report files")
        rows, issues = (compare(args.source, args.archives, extensions, digest) if args.command == "compare"
                        else unique_plan(args.source, extensions, digest))
        write_csv(args.out, rows, COMPARE_FIELDS)
        write_csv(args.errors, issues, ISSUE_FIELDS)
        from collections import Counter
        print(f"{len(rows)} source files; {dict(Counter(r['Status'] for r in rows))}; {len(issues)} issues.")
        return 2 if issues else 0
    if args.command in ("copy-missing", "copy-chronology", "copy-unique"):
        dest, items = prepare_copy(args.report, args.source, args.destination,
                                   {"copy-missing": "missing", "copy-unique": "unique", "copy-chronology": "chronology"}[args.command])
        print(f"{len(items)} proposed copies to {dest}.")
        if not items:
            print("No eligible rows; no output created.")
            return 0
        if not args.apply:
            print("Preview only. Review report; add --apply to copy.")
            return 0
        failed = perform_copy(dest, items, digest)
        print(f"{len(items)-failed} verified copies; {failed} blocked. See _copy_journal.csv.")
        return 2 if failed else 0
    rows = audit(args.journal, digest)
    write_csv(args.out, rows, JOURNAL_FIELDS)
    fails = sum(r["Status"] != "AUDIT_PASS" for r in rows)
    print(f"{len(rows)-fails}/{len(rows)} journal destinations verified.")
    return 2 if fails else 0
