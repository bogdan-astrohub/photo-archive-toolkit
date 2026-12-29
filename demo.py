"""Generate a small synthetic archive and run the actual CLI. No real media used."""
import argparse
import csv
import struct
import subprocess
import sys
import zlib
from pathlib import Path

BASE = Path(__file__).resolve().parent


def png(rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 24, 24, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + bytes(rgb)*24)*24)) + chunk(b"IEND", b""))


def run(root):
    root = root.resolve()
    root.mkdir()  # refuse an existing folder
    source, backup = root / "incoming", root / "existing-backup"
    camera, screenshots = source / "DCIM" / "Camera", source / "Pictures" / "Screenshots"
    camera.mkdir(parents=True)
    screenshots.mkdir(parents=True)
    backup.mkdir()
    red, green, blue = png((211, 85, 82)), png((42, 155, 110)), png((56, 106, 192))
    files = [(camera / "20250101_090001.png", red),
             (camera / "20250102_090001.png", green),
             (camera / "20250102_090001_copy.png", green),
             (screenshots / "Screenshot_20250103.png", blue)]
    for p, content in files:
        p.write_bytes(content)
    (backup / "different_filename.png").write_bytes(red)
    inventory = root / "inventory.csv"
    # Synthetic EXIFTOOL-shaped inventory, not genuine capture metadata.
    with inventory.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["SourceFile", "FileName", "DateTimeOriginal"])
        writer.writeheader()
        for p, _ in files:
            writer.writerow({"SourceFile": str(p), "FileName": p.name, "DateTimeOriginal": ""})

    def cli(*args):
        print("\n>", " ".join(str(a) for a in args), flush=True)
        subprocess.run([sys.executable, str(BASE / "archive_tool.py"), *map(str, args)], check=True)

    cli("duplicates", source, "--out", root/"duplicates.csv", "--errors", root/"scan_errors.csv")
    cli("compare", source, backup, "--out", root/"comparison.csv", "--errors", root/"comparison_errors.csv")
    cli("copy-missing", root/"comparison.csv", "--source", source, "--destination", root/"recovered")
    cli("copy-missing", root/"comparison.csv", "--source", source, "--destination", root/"recovered", "--apply")
    cli("audit", root/"recovered"/"_copy_journal.csv", "--out", root/"recovery_audit.csv")
    cli("unique-plan", source, "--out", root/"unique_plan.csv", "--errors", root/"unique_errors.csv")
    cli("copy-unique", root/"unique_plan.csv", "--source", source, "--destination", root/"unique_archive", "--apply")
    cli("audit", root/"unique_archive"/"_copy_journal.csv", "--out", root/"unique_audit.csv")
    cli("chronology", inventory, "--out", root/"chronology.csv")
    cli("copy-chronology", root/"chronology.csv", "--source", source, "--destination", root/"chronological_archive", "--apply")
    cli("audit", root/"chronological_archive"/"_copy_journal.csv", "--out", root/"chronology_audit.csv")
    print(f"\nDemo completed: {root}\nOriginal synthetic files remain unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="demo-output", help="New folder that must not exist")
    args = parser.parse_args()
    run(Path(args.out))
