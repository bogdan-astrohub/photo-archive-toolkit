import csv
import tempfile
import unittest
from pathlib import Path
from archive_tool import digest, EXTENSIONS, write_csv, plan_chronology
from archive_actions import (compare, unique_plan, prepare_copy, perform_copy, audit,
                             COMPARE_FIELDS, safe_relative)


class TestActions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.archive = self.root / "archive"
        self.source.mkdir()
        self.archive.mkdir()
        (self.source / "one.jpg").write_bytes(b"abc")
        (self.source / "two.jpg").write_bytes(b"xyz")
        (self.archive / "renamed.bin").write_bytes(b"abc")

    def report(self, rows):
        p = self.root / "plan.csv"
        write_csv(p, rows, COMPARE_FIELDS)
        return p

    def test_compare_copy_and_audit(self):
        rows, issues = compare(self.source, [self.archive], EXTENSIONS, digest)
        self.assertFalse(issues)
        self.assertEqual({Path(r["SourcePath"]).name: r["Status"] for r in rows},
                         {"one.jpg": "MATCH", "two.jpg": "MISSING"})
        report = self.report(rows)
        dest, items = prepare_copy(report, self.source, self.root / "recovered", "missing")
        self.assertFalse(dest.exists())
        self.assertEqual(perform_copy(dest, items, digest), 0)
        self.assertEqual((dest / "two.jpg").read_bytes(), b"xyz")
        self.assertEqual((self.source / "two.jpg").read_bytes(), b"xyz")
        j = dest / "_copy_journal.csv"
        self.assertEqual(audit(j, digest)[0]["Status"], "AUDIT_PASS")
        (dest / "two.jpg").write_bytes(b"bad")
        self.assertEqual(audit(j, digest)[0]["Status"], "AUDIT_FAIL")
        with self.assertRaises(ValueError):
            prepare_copy(report, self.source, dest, "missing")

    def test_changed_source_blocked(self):
        rows, _ = compare(self.source, [self.archive], EXTENSIONS, digest)
        report = self.report(rows)
        (self.source / "two.jpg").write_bytes(b"new")
        dest, items = prepare_copy(report, self.source, self.root / "recovered", "missing")
        self.assertEqual(perform_copy(dest, items, digest), 1)
        self.assertFalse((dest / "two.jpg").exists())
        self.assertEqual(audit(dest / "_copy_journal.csv", digest)[0]["Status"], "AUDIT_FAIL")

    def test_unique_copy(self):
        (self.source / "two-alias.png").write_bytes(b"xyz")
        rows, issues = unique_plan(self.source, EXTENSIONS, digest)
        self.assertFalse(issues)
        self.assertEqual(sum(r["Status"] == "KEEP" for r in rows), 2)
        dest, items = prepare_copy(self.report(rows), self.source, self.root / "unique", "unique")
        self.assertEqual(perform_copy(dest, items, digest), 0)
        self.assertEqual(len([p for p in dest.iterdir() if p.suffix != ".csv"]), 2)
        self.assertEqual(len(list(self.source.iterdir())), 3)

    def test_wrong_root_or_path_traversal_blocked(self):
        rows, _ = compare(self.source, [self.archive], EXTENSIONS, digest)
        for row in rows:
            if row["Status"] == "MISSING":
                row["RelativePath"] = "../outside.jpg"
        with self.assertRaises(ValueError):
            prepare_copy(self.report(rows), self.source, self.root / "new", "missing")
        for value in ("../a.jpg", "/absolute.jpg", "a/CON.jpg", "a/b:bad.jpg", "a\\b.jpg"):
            with self.assertRaises(ValueError):
                safe_relative(value)

    def test_chronological_verified_copy(self):
        p = self.source / "one.jpg"
        rows = plan_chronology([{"SourceFile": str(p), "FileName": p.name,
                                "DateTimeOriginal": "2024:02:01", "Model": "Test"}], ["Test"])
        report = self.root / "plan.csv"
        write_csv(report, rows, list(rows[0]))
        dest, items = prepare_copy(report, self.source, self.root / "sorted", "chronology")
        self.assertEqual(perform_copy(dest, items, digest), 0)
        self.assertEqual((dest / "Camera/2024/02 - February/one.jpg").read_bytes(), b"abc")

    def test_disjoint_roots(self):
        with self.assertRaises(ValueError):
            compare(self.source, [self.root], EXTENSIONS, digest)

    def test_links_are_reported(self):
        try:
            (self.archive / "link.jpg").symlink_to(self.source / "two.jpg")
        except OSError:
            self.skipTest("symlink permission unavailable")
        rows, issues = compare(self.source, [self.archive], EXTENSIONS, digest)
        self.assertTrue(issues)
        self.assertNotIn("MISSING", [r["Status"] for r in rows])


if __name__ == "__main__":
    unittest.main()
