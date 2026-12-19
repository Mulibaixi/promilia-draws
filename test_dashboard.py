import unittest
from dashboard import history, trailing


class DashboardTest(unittest.TestCase):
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
        self.assertEqual([n for r,n,_ in history(rows,coverage)],[3,1,1])
        self.assertEqual(trailing(rows[:2],coverage),1)
        rows[1]["reason"]="类型待核"
        self.assertEqual([n for r,n,_ in history(rows,coverage)],[None,1,None])
        self.assertIsNone(trailing(rows[:2],coverage))
