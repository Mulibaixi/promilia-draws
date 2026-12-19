import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import core


class AdapterTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "archive.db"
        self.row = dict(schema=2, region="rgn1", uid="001", batch_id="b1", index_in_batch=2,
                        pool_type="limited", banner_id=31, item_id="17", rarity=5,
                        drawn_at="2026-11-25T20:05:00Z", raw={"b64": "private"})

    def load(self, source):
        return core.import_bytes(self.db, json.dumps(source).encode())

    def test_single_and_array(self):
        self.assertEqual(self.load(self.row), (1, 0))
        same = dict(self.row, drawn_at="2026-11-26T04:05:00+08:00", draw_id="other")
        self.assertEqual(self.load([dict(same, index_in_batch=10), same]), (1, 1))
        rows = core.records(self.db)
        self.assertEqual(rows[0], dict(kind="", category="", uid="rgn1:001", pool="limited:31", id="b1:002",
                                       name="物品 #17", rarity=5, time="2026-11-26 04:05:00"))
        self.assertEqual(rows[1]["id"], "b1:010")
        self.assertEqual(self.load(rows), (0, 2))

    def test_invalid_batch(self):
        for edit in (dict(schema=2.0), dict(schema=3), dict(region=""), dict(uid=False),
                     dict(banner_id=None), dict(pool_type="unknown"), dict(index_in_batch=-1),
                     dict(batch_id=""), dict(item_id=[]), dict(rarity=True),
                     dict(drawn_at="2026-11-25T20:05:00"), dict(drawn_at="2026-11-25T20:05:00+01:60")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.load([self.row, dict(self.row, **edit)])
        self.assertEqual(core.records(self.db), [])
