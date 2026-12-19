import unittest
from stats import summarize


class StatsTest(unittest.TestCase):
    def test_intervals(self):
        for stars, gaps, since in [([], [], None), ([3], [], None), ([4,5], [], 0),
                                   ([4,5,5,3,4,5,3], [1,3], 1)]:
            counts, actual, trailing = summarize([{"rarity": k} for k in stars])
            self.assertEqual((actual, trailing), (gaps, since))
            self.assertEqual(counts[5], stars.count(5))

    def test_account(self):
        from stats import scopes, filtered
        import core
        rows=[dict(uid=u,category=c,pool="同名",rarity=5)
              for u in ("1","2") for c in core.CATEGORIES]
        choices=scopes(rows[:5],core.CATEGORIES)
        account=filtered(rows,"1",choices["账号总览"])
        self.assertEqual(len(account),5)
        self.assertEqual(summarize(account)[1:],([],None))
        for category in core.CATEGORIES:
            self.assertEqual(len(filtered(rows,"1",choices[category+"  /  同名"])),1)
