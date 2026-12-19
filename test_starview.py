import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import core
import starview
from watch import Watcher


def sample():
    return dict(format="yoyo-data", schema_version=1, characters=[], items=[],
                account=dict(uid="999999999999999999999999"),
                gacha=[dict(pool_id=7001,record_id="9999999999999999991",reward_index=i,
                            item_type="1" if i==9 else "9",item_id="101008" if i==9 else "10050",
                            gacha_time_raw=1797422400) for i in (4,2,5,7,9,6,0,1,3,8)],
                promilia=dict(schema_version=1,export_revision=3,shops=[],inventory=[],
                              currencies=[],handbook=[],coverage=dict(gacha=dict(
                                  status="observed",categories={"7":dict(pages=1,complete=True,
                                                                       observedAt=1797422444)}))))


class Integration(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"db"
        self.path=self.db.with_name("data.json")
        self.doc=sample()

    def load(self):
        self.path.write_text(json.dumps(self.doc))
        return core.import_file(self.db,self.path)

    def test_projection(self):
        self.assertEqual(self.load(),(10,0))
        rows=core.records(self.db)
        self.assertEqual([r["raw"]["reward_index"] for r in rows],list(range(9,-1,-1)))
        self.assertFalse(starview.uncertain(rows))
        self.assertEqual(rows[0]["rarity"],5)
        self.assertEqual(rows[0]["category"],"未收录类别 7")
        self.assertTrue(core.coverage(self.db)[rows[0]["uid"],"7"]["complete"])
        core.set_label(self.db,self.doc["account"]["uid"],"7","弦定观测")
        self.assertEqual(core.records(self.db)[0]["category"],"弦定观测")
        target=self.path.with_name("copy.json")
        core.export_file(rows,target)
        self.assertEqual(core.import_file(self.db,target),(0,10))
        self.doc["account"]["uid"]=456
        self.load()
        self.assertEqual(len({r["category"] for r in core.records(self.db)}),2)

    def test_partial_and_ties(self):
        saved=self.doc["gacha"].pop()
        self.load()
        self.assertTrue(all(r["reason"] for r in core.records(self.db)))
        self.doc["gacha"].append(saved)
        self.assertEqual(self.load(),(1,9))
        self.doc["gacha"].append(dict(saved,record_id="77",reward_index=0))
        self.load()
        rows=core.records(self.db)
        self.assertEqual(len(rows),11)
        self.assertTrue(starview.uncertain(rows))
        self.assertTrue(all(not r["reason"] for r in rows))

    def test_monitor(self):
        self.path.write_text(json.dumps(self.doc))
        w=Watcher(self.db,self.path)
        self.addCleanup(w.executor.shutdown)
        def run():
            results=[]
            for _ in range(5):
                if w.pending:
                    w.pending.exception(timeout=4)
                results.append(w.poll())
            return results
        self.assertIn((10,0),run())
        self.doc["gacha"].append(dict(self.doc["gacha"][0],pool_id=7002,
                                       item_id=987654,reward_index=0))
        self.path.write_text(json.dumps(self.doc))
        self.assertIn((1,10),run())
        w.stop()
        self.assertEqual(sum(bool(r["reason"]) for r in core.records(self.db)),1)

    def test_mixed_clock_and_type_conflicts(self):
        self.doc["gacha"]=[dict(self.doc["gacha"][4],record_id="2",reward_index=0,
                                 gacha_time_raw=1797422400000),
                            dict(self.doc["gacha"][1],record_id="3",reward_index=0,
                                 gacha_time_raw=1797422401)]
        self.load()
        rows=core.records(self.db)
        self.assertEqual([r["id"] for r in rows],["2:0","3:0"])
        self.doc["gacha"]=[dict(self.doc["gacha"][1],record_id="4",item_type="1")]
        self.load()
        self.assertEqual(sum(bool(r["reason"]) for r in core.records(self.db)),1)

    def test_nested_uid_conflict(self):
        self.doc["gacha"][-1]["uid"]="1"
        with self.assertRaises(ValueError):
            self.load()
        self.assertEqual(core.records(self.db),[])
