import unittest

import ocr


class OcrTests(unittest.TestCase):
    def test_geometry(self):
        words = [
            dict(x=200, y=12, h=20, text="2026 一 12 一 01 12 ： 00 ： 02"),
            dict(x=0, y=39, h=20, text="记录页"),
            dict(x=100, y=9, h=20, text="五 星"),
            dict(x=0, y=10, h=20, text="星 辰"),
        ]
        self.assertEqual(ocr._rows(words), "? 2026-12-01 12:00:02 5 ? 星辰\n记录页")

    def test_incomplete(self):
        self.assertEqual(ocr._format("月光 2026/12/01 12:00:02"), "? 2026-12-01 12:00:02 ? ? 月光")
        self.assertEqual(ocr._format("无时间 第1页"), "无时间 第1页")

    def test_date_boundary(self):
        self.assertEqual(ocr._format("月光 2026-12-1 12:00:00"), "? 2026-12-01 12:00:00 ? ? 月光")
        ambiguous = "月光 2026-12-112:00:00"
        self.assertEqual(ocr._format(ambiguous), ambiguous)

    def test_numbering(self):
        row = "? 2026-12-01 12:00:00 5 月光"
        result = ocr.number_rows(row+"\n"+row)
        self.assertEqual(result.splitlines()[1].split()[0], "local-20261201120000-0002")
        self.assertEqual(ocr.number_rows(result), result)

    def test_extend_numbered_draft(self):
        row = "? 2026-12-01 12:00:00 5 角色 月光"
        other = row.replace("12:00:00", "12:00:01")
        first = ocr.number_rows(row)
        extended = ocr.number_rows(first+"\n"+other+"\n"+row)
        self.assertEqual(extended, ocr.number_rows(row+"\n"+other+"\n"+row))
        self.assertEqual(extended.splitlines()[0], first)
        with self.assertRaisesRegex(ValueError, "同秒"):
            ocr.number_rows(row+"\n"+first)

    def test_table(self):
        def line(y,*texts):
            return [dict(x=i*200,y=y,h=18,text=t) for i,t in enumerate(texts) if t]
        header = line(20,"","类型","名称","卡池名称","抽卡时间")
        first = line(55,"羁点观测","角色","测试（5星）","活动甲","2026 一 12 · 17 11 ： 40")
        second = line(90,"","灵子","样例(3星)","活动乙","2026-12-17 11:40")
        third = line(125,"","灵子","字迹不清","","2026-12-17")
        rows = ocr._rows(header + first + second + third)
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0],dict(kind="角色",name="测试",pool="活动甲",time="2026-12-17 11:40:00",rarity=5))
        self.assertEqual(rows[1]["pool"],"活动乙")
        self.assertEqual(rows[2]["rarity"],"?")
        self.assertEqual(rows[2]["time"],"?")
        self.assertEqual(rows[2]["pool"],"?")

    def test_pages(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            paths=[Path(tmp)/name for name in ("10.png","2.png")]
            for path in paths:
                path.write_bytes(path.name.encode())
            def table(path):
                return [dict(name=path.name,pool="活动",time="2026-12-17 11:00:00")]
            with patch.object(ocr,"recognize",side_effect=table):
                self.assertEqual(ocr.recognize_pages(paths)[0]["name"],"2.png")
                with self.assertRaises(ValueError):
                    ocr.recognize_pages(paths*2)
            with patch.object(ocr,"recognize",side_effect=lambda path:[dict(table(path)[0],pool=path.name)]):
                with self.assertRaises(ValueError):
                    ocr.recognize_pages(paths)
