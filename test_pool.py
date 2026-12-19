import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import core


class PoolIsolationTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "draws.db"
        self.row = dict(schema=2, region="r1", uid="42", batch_id="a", index_in_batch=1,
                        pool_type="limited", banner_id="7", item_id="99", rarity=5,
                        drawn_at="2026-12-01T00:00:00Z")
        self.batch = [self.row, dict(self.row, pool_type="equip"),
                      dict(self.row, banner_id="8"), dict(self.row, uid="43"),
                      dict(self.row, region="r2")]
        self.assertEqual(self.load(self.batch), (5, 0))

    def load(self, rows):
        return core.import_bytes(self.db, json.dumps(rows).encode())

    def test_same_draw_id(self):
        self.assertEqual(self.load(self.batch[::-1]), (0, 5))
        rows = core.records(self.db)
        self.assertEqual({r["id"] for r in rows}, {"a:001"})
        self.assertEqual({(r["uid"], r["pool"]) for r in rows}, {
            ("r1:42", "limited:7"), ("r1:42", "limited:8"), ("r1:42", "equip:7"),
            ("r1:43", "limited:7"), ("r2:42", "limited:7")})

    def test_cross_pool_rollback(self):
        before = core.records(self.db)
        with self.assertRaises(ValueError):
            self.load([dict(self.row, banner_id="9"), dict(self.row, rarity=4)])
        self.assertEqual(core.records(self.db), before)

    def test_export_roundtrip(self):
        rows = core.records(self.db)
        backup = self.db.with_suffix(".json")
        restored = self.db.with_name("restored.db")
        core.export_file(rows, backup)
        self.assertEqual(core.import_file(restored, backup), (5, 0))
        self.assertEqual(core.records(restored), rows)
        selected = [r for r in rows if (r["uid"], r["pool"]) == ("r1:42", "equip:7")]
        for suffix in (".json", ".csv"):
            path = self.db.with_suffix(suffix)
            core.export_file(selected, path)
            with path.open(encoding="utf-8-sig", newline="") as source:
                data = json.load(source) if suffix == ".json" else list(csv.DictReader(source))
            self.assertEqual([(r["uid"], r["pool"]) for r in data], [("r1:42", "equip:7")])
