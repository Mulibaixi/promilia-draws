from unittest import TestCase
from distribution import samples, bar_values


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
        self.assertEqual(samples(rows,{},("弦定观测","乙"))[0][2],"起点未知")

    def test_empty_category_status(self):
        rows = [self.row(0)]
        for complete, expected in [(True,"无记录"), (False,"分页未完成")]:
            coverage = {("demo","2"): {"complete": complete}}
            self.assertEqual(samples(rows,coverage,(None,None))[1][2], expected)
            self.assertEqual(samples(rows,coverage,(None,None))[2][2], "未观测")

    def test_category_shares(self):
        rows = [self.row(i, star=5 if i in (0, 1, 4, 95) else 3) for i in range(96)]
        rows += [self.row(i, category="羁点观测", star=5) for i in range(2)]
        groups = samples(rows, {}, (None, None))
        first = groups[0][1]
        self.assertEqual(bar_values(first, True), {0: 2/3, 9: 1/3})
        self.assertEqual(bar_values(groups[1][1], True), {0: 1})
        self.assertEqual(bar_values(groups[2][1], True), {})
        self.assertEqual(bar_values(first, False), {0: 2, 9: 1})

    def test_shared_limited_filter(self):
        rows=[dict(self.row(i,"甲" if i<11 else "乙",star=5 if i in (0,11) else 3),
                   raw=dict(pool_id=1001 if i<11 else 1002,record_id=str(i)),
                   code="1",reason="") for i in range(12)]
        coverage={("demo","1"):{"complete":True}}
        self.assertEqual(samples(rows,coverage,("弦定观测","乙"))[0][1],{1:1})
        self.assertEqual(samples(rows,coverage,(None,None))[0][1],{0:1,1:1})
        rows[2]["reason"]="奖励待核"
        self.assertFalse(samples(rows,coverage,(None,None))[0][1])
        self.assertEqual(samples(rows,coverage,("弦定观测","乙"))[0][2], "奖励待核")
        rows[2]["reason"] = ""
        coverage["demo","1"]["complete"] = False
        self.assertEqual(samples(rows,coverage,(None,None))[0][2], "分页未完成")
