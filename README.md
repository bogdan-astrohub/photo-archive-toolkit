# Photo Archive Toolkit

**A local-first tool for recovering, deduplicating and verifying personal photo and video archives.**

[![Tests](https://github.com/bogdan-astrohub/photo-archive-toolkit/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/bogdan-astrohub/photo-archive-toolkit/actions/workflows/tests.yml)

Phone migrations and scattered backups can leave identical files under different names, gaps in photo collections, and unclear provenance. This project approaches that problem as a data-integrity and reproducibility challenge. It began as a real recovery workflow involving Android devices, a Windows laptop and an external drive.

**Portfolio release: v0.1.0.** The portable CLI works on folders of local media, and includes a synthetic end-to-end demo. An optional experimental Android GUI is included. This release intentionally does not automatically delete, overwrite or move original media.

## Workflow

```mermaid
flowchart LR
    A[Android / existing backups] --> B[Inventory and comparison]
    B --> C[Size then SHA-256]
    C --> D[Review duplicates and gaps]
    D --> E[Verified copy to new folder]
    E --> F[Independent checksum audit]
    B --> G[Metadata chronology plan]
    G --> E
```

| Feature | Command / component |
|---|---|
| Find identical content, including renamed copies | `duplicates` |
| Find media absent from existing archives | `compare` |
| Recover missing files without overwrites | `copy-missing` |
| Plan and create a deduplicated **copy** | `unique-plan`, `copy-unique` |
| Date and source classification from metadata | `chronology`, `copy-chronology` |
| Re-hash copied files against their recorded SHA-256 | `audit` |
| Android USB comparison and recovery | `android/PhotoBackup.pyw` |

## Quick start (working demonstration)

Install [Python 3.10+](https://www.python.org/downloads/). No pip packages are needed for the CLI.

Extract the ZIP, open its project folder and on Windows double-click **Run_Demo.bat**, or run:

```sh
python demo.py
```

The demo generates four tiny synthetic PNGs and a backup containing a renamed copy. It runs the real reporting, recovery, deduplicated copy, chronological copy and audit commands. All generated files go in a new `demo-output/` folder. A rerun needs a different output path, e.g. `python demo.py --out demo-output-2`.

Expected results: four incoming media files, two byte-identical duplicate occurrences, one existing match, three missing occurrences, three distinct content hashes, and passing copy audits. The demo media are colour tiles; nothing from the real archive is included.

## Use on your own files

Paths here are examples. Replace them with your own paths and keep generated reports in a private folder outside the source trees. These examples assume Windows Command Prompt opened in the project directory; on Linux/macOS, substitute local path syntax. Make a separate backup before reorganising irreplaceable data. Keep inputs stable throughout a run.

### 1. Find exact duplicates

```cmd
python archive_tool.py duplicates "E:\PhotoBackups" --out duplicates.csv --errors scan_errors.csv
```

The CSV contains every occurrence of each matching hash. A same-size file alone is never considered a match. Review errors and excluded links/offline placeholders. The report does not select files to remove.

### 2. Compare an incoming folder with existing archives

```cmd
python archive_tool.py compare "C:\IncomingPhotos" "E:\PhotoBackups" --out comparison.csv --errors comparison_errors.csv
```

Add more existing backup roots to the command as needed. Source media are filtered by supported extensions; target candidates can have any extension. `MATCH` means an exact readable hash was found. `MISSING` means no match in the declared scope, not necessarily lost everywhere. If enumeration/hashing encountered reported issues, unmatched entries are marked `UNVERIFIED`. Inspect the errors CSV even when results look good.

Preview, then explicitly enable copying:

```cmd
python archive_tool.py copy-missing comparison.csv --source "C:\IncomingPhotos" --destination "E:\RecoveredPhotos"
python archive_tool.py copy-missing comparison.csv --source "C:\IncomingPhotos" --destination "E:\RecoveredPhotos" --apply
python archive_tool.py audit "E:\RecoveredPhotos\_copy_journal.csv" --out recovery_audit.csv
```

The destination must be a **new folder** with an existing parent and sufficient free space. Originals stay in place. Copies retain their source-relative names; duplicate occurrences are intentionally preserved in this operation. Source hashes are checked against the comparison report and destination hashes are checked after copying.

### 3. Build a separate deduplicated snapshot

```cmd
python archive_tool.py unique-plan "E:\PhotoBackups" --out unique_plan.csv --errors unique_errors.csv
python archive_tool.py copy-unique unique_plan.csv --source "E:\PhotoBackups" --destination "F:\UniquePhotos"
python archive_tool.py copy-unique unique_plan.csv --source "E:\PhotoBackups" --destination "F:\UniquePhotos" --apply
python archive_tool.py audit "F:\UniquePhotos\_copy_journal.csv" --out unique_audit.csv
```

The planner selects one representative per size-and-SHA-256 combination, in case-insensitive path order. Review `KEEP` and `DUPLICATE_SOURCE` rows before proceeding: this is a byte-unique snapshot, not an intelligent choice of the best contextual copy. Do not apply it to curated albums if their distinct placements need preservation. Originals are never removed. Exclude quarantine and unrelated folders by choosing your input scope.

### 4. Plan chronological organisation

Install [ExifTool](https://exiftool.org/). From Command Prompt:

```cmd
exiftool -r -csv -ext jpg -ext jpeg -ext png -ext heic -ext webp -ext dng -ext mp4 -ext mov -ext 3gp -ext mkv -FileName -Directory -FileType -DateTimeOriginal -CreateDate -MediaCreateDate -FileModifyDate -Make -Model -ImageWidth -ImageHeight -FileSize# "E:\PhotoBackups" > inventory.csv
python archive_tool.py chronology inventory.csv --model "ExamplePhoneModel" --out chronology.csv
```

Use the exact model metadata for your own camera(s), repeat `--model` for several, or omit it. The ExifTool example is not an exhaustive format list. Date and origin are evidence, not proof.

Proposed structure:

```text
Photo Archive/
  Camera/2025/01 - January/
  Other/2025/01 - January/
  Screenshots/2025/01 - January/
  Review/  (manual decisions only)
```

Review the report before copying; `REVIEW` and `COLLISION_REVIEW` are never copied automatically. Use a fresh inventory of the intended source, excluding intentional albums and quarantine. WhatsApp filename dates may be sharing dates. The portable copy operation does not deduplicate the chronology plan or independently infer curated albums.

```cmd
python archive_tool.py copy-chronology chronology.csv --source "E:\PhotoBackups" --destination "F:\PhotoArchive"
python archive_tool.py copy-chronology chronology.csv --source "E:\PhotoBackups" --destination "F:\PhotoArchive" --apply
python archive_tool.py audit "F:\PhotoArchive\_copy_journal.csv" --out chronology_audit.csv
```

### 5. Android recovery (optional)

See [Android setup](android/START_HERE.txt). The included original GUI compares accessible shared Android media using ADB and copies missing content after confirmation. It requires Python with tkinter, Android platform-tools, an unlocked and authorised phone, and USB debugging. Disable USB debugging after use. This cannot access all private app data, cloud-only photos, or separate SD cards. Compatibility with every Android device is not guaranteed.

## Real-world case study

The original Windows recovery project processed a multi-device personal archive. Its documented checkpoint included:

| Metric | Recorded outcome |
|---|---:|
| Recorded active and quarantined paths | 114,487 |
| Exact duplicate groups with a freshly verified active copy | 25,237 / 25,237 |
| Quarantined copies freshly verified | 38,050 / 38,050 |
| Quarantined data | about 22.02 GiB |
| Freshly SHA-256 checked files in final duplicate audit | 64,456 |

The other active paths were checked by size and presence, not freshly hashed in that final audit; four exceptions were subsequently confirmed as intentional deletions. These are aggregate historical outcomes of the **original bespoke workflow**, not a performance benchmark or a claim that this public version was used unchanged on the original archive. No raw inventory, media, private paths or hashes are distributed.

Read the detailed [case study](docs/case-study.md), [workflow](docs/workflow.md) and [design notes](docs/design.md).

## Safety and limitations

- Reports can contain revealing filenames, paths, metadata and hashes. Do not commit them. Open CSVs as inert text or import columns as text.
- The CLI only copies into a fresh output directory and uses exclusive file creation. Preview is the default for copy commands. Blocked outputs or interrupted partial copies are not considered verified; inspect the journal and use a new destination when retrying.
- The audit checks copied destinations against recorded hashes, not all underlying backups, file permissions, or the completeness of your entire photo history. A matching copy on the same physical disk is not an independent backup.
- Link-like and offline files are skipped or blocked rather than deliberately followed. Close software that modifies source or destination files while operating. This is not designed to withstand concurrent malicious filesystem changes.
- Exact duplicates are not visual near-duplicates. Copies preserve content bytes, not necessarily filesystem creation time, NTFS alternate streams, ACLs, hardlink relationships or all file metadata.
- Original quarantine/move scripts were tailored to a specific private archive; they are not shipped. The public release produces a deduplicated copy rather than moving or deleting originals. Keep intentional albums and native messaging structure.
- digiKam or Google Photos can be used after verified recovery for browsing, tagging and face recognition; those functions are not implemented by this code.

## Development

```sh
python -m unittest discover -s tests -v
python archive_tool.py --help
```

Tests operate on temporary synthetic directories. A GitHub Actions workflow is included for Windows and Linux, Python 3.10 and 3.12. It will run once pushed to GitHub. See [validation results](docs/validation.md) and [publishing instructions](docs/PUBLISH_TO_GITHUB.md).

## Project status and license

This is a portable early release derived from a real-world personal data engineering project. The original owner directed the archive policy, review decisions and verification workflow. The public code has been tested with synthetic local files; the Android GUI is experimental. A redistribution license has not yet been selected.
