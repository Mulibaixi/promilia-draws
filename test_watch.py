import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import core
from watch import Watcher


class WatchTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "history.json"
        self.db = self.path.with_suffix(".db")
        self.w = Watcher(self.db, self.path)
        self.addCleanup(self.w.executor.shutdown)
        self.row = dict(uid="1", pool="A", id=1, name="a",
                        time="2026-11-01 01:01:01", rarity=4)

    def tick(self):
        if self.w.pending:
            self.w.pending.exception(timeout=3)
        return self.w.poll()

    def test_poll(self):
        self.path.write_text(json.dumps([self.row]))
        self.assertIsNone(self.tick())
        self.assertIsNone(self.tick())
        self.assertEqual(self.tick(), (1, 0))
        self.path.touch()
        for _ in range(4):
            self.assertIsNone(self.tick())
        self.path.write_text("[")
        with self.assertRaises(ValueError):
            for _ in range(5):
                self.tick()
        for _ in range(4):
            self.assertIsNone(self.tick())
        self.path.write_text(json.dumps([self.row, dict(self.row, id=2)]))
        self.assertIn((1, 1), [self.tick() for _ in range(5)])
        self.w.stop()
        self.assertIsNone(self.w.poll())
        self.assertEqual(len(core.records(self.db)), 2)

    def test_reject(self):
        for path in ("//example/share/a.json", self.db):
            with self.assertRaises(ValueError):
                Watcher(self.db, path)
        with patch("watch.stat.S_ISLNK", return_value=True):
            with self.assertRaises(ValueError):
                self.w._signature()
