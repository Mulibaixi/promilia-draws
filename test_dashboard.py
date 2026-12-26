import unittest
from dashboard import history, trailing, page_counts


class DashboardTest(unittest.TestCase):
    def test_pagination_includes_future_categories(self):
        rows = [dict(uid="me",code="7")]
        coverage = {("me",k):dict(complete=True) for k in ("1","2","8","9","10")}
        coverage["me","11"] = dict(complete=False)
        coverage["other","12"] = dict(complete=True)
        self.assertEqual(page_counts(rows, coverage, (None,None)), (5,7))
        self.assertEqual(page_counts(rows, coverage, ("未收录类别 7",None)), (0,1))

    def test_two_golds_in_one_batch_newest_first(self):
        rows = [dict(uid="demo", category="弦定观测", code="1", pool="甲", time="12:00:00",
                     raw=dict(pool_id=1001, record_id="1", reward_index=i),
                     rarity=5 if i in (8, 3) else 3, reason="")
                for i in reversed(range(10))]
        events = history(rows, {("demo", "1"): {"complete": True}})
        self.assertEqual([(e.row["raw"]["reward_index"], e.label) for e in events],
                         [(3, "5"), (8, "首金 2")])

    def test_trailing_requires_shared_progress(self):
        def draw(pool, star, time):
            return dict(uid="demo", category="角色常驻", code="9", pool=str(pool),
                        raw=dict(pool_id=pool, record_id=time), time=time, rarity=star, reason="")
        rows = [draw(9001, 5, "1"), draw(9002, 3, "2")]
        coverage = {("demo", code): dict(complete=True) for code in ("1", "9")}
        self.assertIsNone(trailing(rows, coverage))
        limited = [dict(r, code="1", category="弦定观测", raw=dict(r["raw"],pool_id=i))
                   for i, r in enumerate(rows, 1001)]
        self.assertEqual(trailing(limited, coverage), 1)
        self.assertIsNone(trailing([limited[0], rows[1]], coverage))

    def test_interval_labels(self):
        rows = [dict(uid="demo", category="弦定观测", code="1", pool="甲", time=str(i),
                     rarity=star, raw=dict(pool_id=1001, record_id=str(i)), reason="")
                for i,star in enumerate((5,3,5))]
        def labels(coverage):
            return [e.label for e in history(rows,coverage)]
        complete = {("demo","1"): {"complete": True}}
        self.assertEqual(labels(complete), ["2","首金 1"])
        self.assertEqual(labels({}), ["2","分页未知"])
        self.assertEqual(labels({("demo","1"): {"complete": False}}), ["分页未完成"]*2)
        rows[1]["time"] = "0"
        self.assertEqual(labels(complete), ["同秒多批"]*2)
        rows[1]["raw"]["record_id"] = "0"
        self.assertEqual(labels(complete), ["2","首金 1"])
        rows[1]["reason"] = "批次不全"
        self.assertEqual(labels(complete), ["批次不全"]*2)

    def test_same_category_only(self):
        rows=[]
        def draw(pool,code,rarity):
            rows.append(dict(uid="demo",category=code,pool=pool,code=code,reason="",rarity=rarity,
                             time=f"2026-12-17 11:00:0{len(rows)}",raw=dict(pool_id=pool,record_id=str(len(rows)))))
        draw("A","1",5)
        draw("A","1",3)
        draw("B","2",5)
        draw("C","1",4)
        draw("C","1",5)
        coverage={("demo",k):dict(complete=True) for k in ("1","2")}
        self.assertEqual([e.distance for e in history(rows,coverage)],[3,1,1])
        self.assertEqual(trailing(rows[:2],coverage),1)
        rows[1]["reason"]="类型待核"
        self.assertEqual([e.distance for e in history(rows,coverage)],[None,1,None])
        self.assertIsNone(trailing(rows[:2],coverage))
