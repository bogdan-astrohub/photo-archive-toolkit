import tempfile
import unittest
from pathlib import Path
from archive_tool import scan_duplicates, plan_chronology, date_from_row

class TestArchive(unittest.TestCase):
    def row(self, path, **fields):
        return {"SourceFile": path, "FileName": path.rsplit("/", 1)[-1], **fields}
    def test_duplicates_by_bytes_not_name_or_size(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.jpg").write_bytes(b"abc")
            (root / "b.png").write_bytes(b"abc")
            (root / "c.jpg").write_bytes(b"xyz")
            (root / "d.jpg").write_bytes(b"longer")
            rows, errors, count = scan_duplicates([root, root])
            self.assertEqual(count, 4)
            self.assertEqual(len(rows), 2)
            self.assertFalse(errors)
            self.assertEqual(len({r["SHA256"] for r in rows}), 1)
            self.assertEqual({Path(r["Path"]).name for r in rows}, {"a.jpg", "b.png"})
    def test_capture_date_and_camera(self):
        row = self.row("X:/DCIM/Camera/20250204_093000.jpg", DateTimeOriginal="2024:12:31 23:59:00")
        p = plan_chronology([row])[0]
        self.assertEqual(p["ProposedRelativePath"], "Camera/2024/12 - December/20250204_093000.jpg")
    def test_whatsapp_date(self):
        row = self.row("X:/WhatsApp/IMG-20250301-WA0001.jpg")
        p = plan_chronology([row])[0]
        self.assertEqual(p["Category"], "Other")
        self.assertIn("sharing date", p["DateConfidence"])
    def test_declared_model_overrides_whatsapp_location(self):
        row = self.row("X:/WhatsApp/IMG-20250301-WA0001.jpg", Model="Demo")
        self.assertEqual(plan_chronology([row], ["Demo"])[0]["Category"], "Camera")
    def test_unknown_and_modified_date(self):
        row = self.row("X:/DCIM/Camera/random.jpg", FileModifyDate="2025:01:02 11:10:00")
        self.assertIsNone(date_from_row(row)[0])
        self.assertEqual(plan_chronology([row], allow_modified=True)[0]["Status"], "REVIEW")
    def test_collision_case_insensitive(self):
        rows = [self.row("X:/DCIM/Camera/20250101_001.jpg"), self.row("Y:/DCIM/Camera/20250101_001.JPG")]
        self.assertEqual([x["Status"] for x in plan_chronology(rows)], ["COLLISION_REVIEW"]*2)
    def test_invalid_date(self):
        self.assertIsNone(date_from_row(self.row("X:/20250230.jpg"))[0])
    def test_windows_path(self):
        row = {"SourceFile": r"X:\DCIM\Camera\20240101_010101.jpg", "FileName":"20240101_010101.jpg"}
        self.assertEqual(plan_chronology([row])[0]["Category"], "Camera")

if __name__ == "__main__":
    unittest.main()
