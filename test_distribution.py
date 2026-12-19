from unittest import TestCase
from distribution import samples


class DistributionTests(TestCase):
    def row(self,i,pool="甲",category="弦定观测",star=3):
        return dict(uid="demo",category=category,pool=pool,time=str(i),rarity=star)

    def test_manual_boundaries_and_empty(self):
        rows=[self.row(i,star=5 if i in (0,10,21,112) else 3) for i in range(113)]
        groups=samples(rows,{},(None,None))
        self.assertEqual(len(groups),5)
        self.assertEqual(groups[0][1],{0:1,1:1,9:1})
        self.assertIn("未知",groups[0][2])
        self.assertEqual(groups[1][2],"未观测")
        rows.append(self.row(114,pool="乙",star=5))
        self.assertEqual(samples(rows,{},("弦定观测","乙"))[0][2],"间隔未知")

    def test_shared_limited_filter(self):
        rows=[dict(self.row(i,"甲" if i<11 else "乙",star=5 if i in (0,11) else 3),
                   raw=dict(pool_id=1001 if i<11 else 1002,record_id=str(i)),
                   code="1",reason="") for i in range(12)]
        coverage={("demo","1"):{"complete":True}}
        self.assertEqual(samples(rows,coverage,("弦定观测","乙"))[0][1],{1:1})
        self.assertEqual(samples(rows,coverage,(None,None))[0][1],{0:1,1:1})
        rows[2]["reason"]="奖励待核"
        self.assertFalse(samples(rows,coverage,(None,None))[0][1])
