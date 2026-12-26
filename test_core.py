import csv
import sqlite3
from contextlib import closing
from core import backup_database
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core import import_file, import_rows, records, export_file


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "draws.db"
        self.row = dict(uid="42", pool="测试", id="1", time="2026-01-01 09:30:00", name="A", rarity=5)

    def test_backup_database(self):
        import_file(self.db, Path(__file__).with_name("example.json"))
        import_file(self.db, Path(__file__).with_name("star-example.json"))
        with closing(sqlite3.connect(self.db)) as db:
            expected = list(db.iterdump())
            first = backup_database(self.db, self.db.parent)
        import_rows(self.db, [self.row])
        second = backup_database(self.db, self.db.parent)
        self.assertNotEqual(first, second)
        with closing(sqlite3.connect(first)) as copy:
            self.assertEqual(list(copy.iterdump()), expected)
        self.assertEqual(records(second), records(self.db))

    def test_incremental(self):
        example = Path(__file__).with_name("example.json")
        self.assertEqual(import_file(self.db, example), (6, 0))
        self.assertEqual(import_file(self.db, example), (0, 6))
        rows = records(self.db)
        self.assertEqual([row["id"] for row in rows], list(map(str, range(8, 14))))
        backup = self.db.with_suffix(".json")
        export_file(rows, backup)
        restored = self.db.with_name("restored.db")
        import_file(restored, backup)
        self.assertEqual(records(restored), rows)

    def test_keys_and_rollback(self):
        row = self.row
        batch = [row, dict(row, uid=42), dict(row, pool="B"), dict(row, uid="2")]
        self.assertEqual(import_rows(self.db, batch), (3, 1))
        before = records(self.db)
        with self.assertRaises(ValueError):
            import_rows(self.db, [dict(row, id=2), dict(row, name="B")])
        self.assertEqual(records(self.db), before)

    def test_invalid(self):
        for change in [dict(rarity=True), dict(rarity=6), dict(time="2026-02-29 10:00:00"),
                       dict(id=None), dict(uid=" "), dict(name="\0"), dict(token="extra")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                import_rows(self.db, [self.row, dict(self.row, **change)])
        source = self.db.with_suffix(".json")
        for data in (b"[]", b"[", b"\xff", b'[{"id":1,"id":2}]'):
            source.write_bytes(data)
            with self.assertRaises(ValueError):
                import_file(self.db, source)
        self.assertEqual(records(self.db), [])

    def test_mixed_export_preserves_target(self):
        import_file(self.db, Path(__file__).with_name("star-example.json"))
        star = records(self.db)[0]
        for suffix in (".json", ".csv"):
            target = self.db.with_suffix(suffix)
            target.write_bytes(b"original")
            for rows in ([star, self.row], [self.row, star]):
                with self.assertRaisesRegex(ValueError, "不能混合导出"):
                    export_file(rows, target)
                self.assertEqual(target.read_bytes(), b"original")

    def test_csv(self):
        target = self.db.with_suffix(".csv")
        export_file([dict(self.row, name="=SUM(1,2)", pool="@test")], target)
        with target.open(encoding="utf-8-sig", newline="") as source:
            row = next(csv.DictReader(source))
        self.assertEqual(row["name"], "'=SUM(1,2)")
        self.assertEqual(row["pool"], "'@test")
