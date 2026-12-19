from contextlib import closing
import csv
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import core


class CategoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "history.db"
        self.row = dict(uid="1", pool="同名活动", id="12", name="魂引",
                        time="2026-12-17 11:17:00", rarity=3)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("""CREATE TABLE draws (
                uid TEXT, pool TEXT, id TEXT, name TEXT, time TEXT, rarity INTEGER,
                PRIMARY KEY(uid, pool, id))""")
            db.execute("INSERT INTO draws VALUES (?,?,?,?,?,?)", tuple(self.row.values()))

    def test_upgrade_and_export(self):
        self.assertEqual(core.records(self.db), [dict(self.row, category="", kind="")])
        self.assertEqual(core.import_rows(self.db, [self.row]), (0, 1))
        batch = [dict(self.row, category=c, kind="灵子") for c in core.CATEGORIES]
        self.assertEqual(core.import_rows(self.db, batch), (5, 0))
        self.assertEqual(core.import_rows(self.db, batch), (0, 5))
        records = core.records(self.db)
        self.assertEqual(len(records), 6)
        backup = self.db.with_suffix(".json")
        core.export_file(records, backup)
        restored = self.db.with_name("restored.db")
        self.assertEqual(core.import_file(restored, backup), (6, 0))
        self.assertEqual(core.records(restored), records)
        csv_path = self.db.with_suffix(".csv")
        core.export_file(records, csv_path)
        with csv_path.open(encoding="utf-8-sig", newline="") as source:
            self.assertEqual([(r["kind"], r["category"]) for r in csv.DictReader(source)],
                             [(r["kind"], r["category"]) for r in records])

    def test_conflict_and_invalid_input(self):
        r = dict(self.row, category="弦定观测", kind="灵子")
        core.import_rows(self.db, [r])
        before = core.records(self.db)
        for changes in [dict(kind="角色"), dict(kind=None), dict(category="无效池"),
                        dict(category=False), dict(kind="其他")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                core.import_rows(self.db, [dict(r, id="13"), dict(r, **changes)])
            self.assertEqual(core.records(self.db), before)

    def test_failed_upgrade_rolls_back(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE legacy_draws (x TEXT)")
        with self.assertRaises(sqlite3.DatabaseError):
            core.records(self.db)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT * FROM draws").fetchall(), [tuple(self.row.values())])
