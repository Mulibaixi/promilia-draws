import sqlite3
import unittest
import starstore as s


class StarTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        s.init(self.db)
        self.r = dict(pool_id=1, record_id="9100000000000011111", reward_index=0)
        self.doc = dict(format="yoyo-data", schema_version=1, characters=[], items=[],
                        account=dict(uid="0012"), gacha=[self.r])

    def test_keys_and_transaction(self):
        d = self.doc
        d["gacha"] += [dict(self.r, pool_id=2), dict(self.r, reward_index=1)]
        self.assertEqual(s.ingest(self.db,d),(3,0))
        self.assertEqual(s.ingest(self.db,d),(0,3))
        s.ingest(self.db,dict(d,account=dict(uid=12)))
        self.assertEqual(len(s.rows(self.db)),6)
        self.assertEqual(s.rows(self.db)[0]["uid"],"0012")
        self.db.rollback()
        self.assertEqual(s.rows(self.db),[])

    def test_enrich(self):
        s.ingest(self.db,self.doc)
        self.r.update(item_id=3, item_type="4",category=1,gacha_time_raw=0)
        self.assertEqual(s.ingest(self.db,self.doc),(0,1))
        before = s.rows(self.db)
        self.assertEqual(before[0]["item_id"],"3")
        self.doc["gacha"] = [dict(self.r,pool_id=2),dict(self.r,gacha_time_raw=2)]
        with self.assertRaises(ValueError):
            s.ingest(self.db,self.doc)
        self.assertEqual(s.rows(self.db),before)

    def test_coverage(self):
        for status, stamp, pages in [("observed",1,4),("observed",3,0),
                                     ("observed",2,7),("unobserved",4,9)]:
            g = dict(status=status,categories={"2":dict(observedAt=stamp,pages=pages,complete=pages>1)})
            self.doc["promilia"] = dict(coverage=dict(gacha=g))
            s.ingest(self.db,self.doc)
        self.assertEqual(s.coverage(self.db),[dict(uid="0012",code="2",pages=0,complete=False,observedAt=3)])

    def test_reject_bad_category_key_before_saving(self):
        for code in ("01", "7"*5000):
            g = dict(status="observed",categories={code:dict(pages=1, complete=True)})
            self.doc["promilia"] = dict(coverage=dict(gacha=g))
            with self.assertRaisesRegex(ValueError, "分页类别"):
                s.ingest(self.db,self.doc)
            self.assertEqual(s.rows(self.db),[])

    def test_invalid(self):
        for change in [dict(schema_version=True),dict(items=None),dict(account=dict(uid="000")),
                       dict(account=dict(uid=2**53)),dict(gacha=[dict(self.r,item_id=True)]),
                       dict(gacha=[dict(self.r,pool_id="1")]),dict(gacha=[dict(self.r,reward_index=-1)])]:
            with self.assertRaises(ValueError):
                s.ingest(self.db,dict(self.doc,**change))

    def test_fallback(self):
        self.doc["exported_at"]="2026-01-01T00:00:00Z"
        for pages,complete in [(3,True),(1,False),(0,False),(3,True)]:
            g = dict(status="observed",categories={"1":dict(pages=pages,complete=complete)})
            self.doc["promilia"] = dict(coverage=dict(gacha=g))
            s.ingest(self.db,self.doc)
        self.assertEqual(s.coverage(self.db),[dict(uid="0012",code="1",pages=1,complete=False,observedAt=1767225600)])
        self.doc["promilia"]["schema_version"] = 2
        with self.assertRaises(ValueError):
            s.ingest(self.db,self.doc)

    def test_verified_upgrade(self):
        from starview import document
        self.db.execute("DROP TABLE star_draws")
        self.db.execute("""CREATE TABLE star_draws (
            uid TEXT,pool_id INTEGER,record_id TEXT,reward_index INTEGER,
            item_type TEXT,item_id TEXT,gacha_time_raw INTEGER,category TEXT,
            PRIMARY KEY(uid,pool_id,record_id,reward_index))""")
        self.db.execute("INSERT INTO star_draws VALUES ('0012',1,?,0,NULL,NULL,NULL,NULL)",
                        (self.r["record_id"],))
        s.init(self.db)
        s.init(self.db)
        self.assertIsNone(s.rows(self.db)[0]["verified"])
        for value, expected in [(False,False),(True,True),(False,True)]:
            self.r["verified"] = value
            self.assertEqual(s.ingest(self.db,self.doc),(0,1))
            row = s.rows(self.db)[0]
            self.assertIs(row["verified"],expected)
            self.assertIs(document([dict(raw=row)])["gacha"][0]["verified"],expected)
        del self.r["verified"]
        s.ingest(self.db,self.doc)
        self.assertIs(s.rows(self.db)[0]["verified"],True)
        self.r["verified"] = 1
        with self.assertRaises(ValueError):
            s.ingest(self.db,self.doc)
