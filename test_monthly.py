import unittest

from monthly import summarize, Tally
from stats import detail_matches, filtered


class CalendarTests(unittest.TestCase):
    def setUp(self):
        row = dict(uid="a", category="弦定观测", pool="测试", name="甲", id="1",
                   time="2026-12-31 23:59:59", rarity=5)
        self.rows = [row, dict(row, uid="b"), dict(row, id="2", rarity=4),
                     dict(row, category="羁点观测", reason="批次不全"),
                     dict(row, time="", reason="时间待核"),
                     dict(row, id="2026-12-31", time="2027-01-01 00:00:00")]

    def test_calendar_boundaries(self):
        months, missing = summarize(filtered(self.rows, "a", (None, None)))
        self.assertEqual(missing, 1)
        self.assertEqual(list(months), ["2027-01", "2026-12"])
        self.assertEqual(months["2027-01"].days, {1: Tally(1, 1, 0)})
        december = months["2026-12"]
        self.assertEqual(december.total, Tally(2, 1, 1))
        self.assertEqual(december.days, {31: december.total})
        self.assertEqual(december.banners, {("弦定观测", "测试"): Tally(2, 1, 0),
                                            ("羁点观测", "测试"): Tally(0, 0, 1)})
        pending, _ = summarize(filtered(self.rows, "a", ("羁点观测", "测试")))
        self.assertEqual(pending["2026-12"].total, Tally(0, 0, 1))
        self.assertEqual(summarize([self.rows[4]]), ({}, 1))

    def test_date_drilldown_matches_time_only(self):
        rows = filtered(self.rows, "a", (None, None))
        self.assertEqual(len(detail_matches(rows, "2026-12-31", False)), 4)
        self.assertEqual(len(detail_matches(rows, "日期 2026-12-31", False)), 3)
        self.assertEqual(detail_matches(rows, "日期 2026-12", True), [self.rows[0]])
