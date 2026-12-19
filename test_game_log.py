from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from game_log import candidates

SHOW = "[23:59:59.525][1][Important]-[[大世界]]-[SceneVisibility] UITag page=pageGachaShow, active=True,\n"
STACK = " GachaManager:OnReceiveGacha(Int32, SCDoGachaRsp)\n"


class LogTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve() / "PersistentDataPath" / "Log"
        self.folder.mkdir(parents=True)
        self.path = self.folder / "MJLog_2026_1231_2350_37.log"

    def test_rollover_and_duplicate(self):
        first = SHOW + "frame\n" * 29 + STACK
        self.path.write_text(first * 2 + first.replace("23:59:59", "00:01:00"), encoding="utf8")
        self.assertEqual(candidates(self.folder), ["2026-12-31 23:59:59", "2027-01-01 00:01:00"])

    def test_false_positives(self):
        self.path.write_text(SHOW + "frame\n" * 30 + STACK + SHOW +
                             "[23:59:59.526] next\n" + STACK +
                             SHOW.replace("True", "False") + STACK, encoding="utf8")
        for name in ("MJLog_2026_0231_2350_37.log", "private.log"):
            (self.folder / name).write_text(SHOW + STACK, encoding="utf8")
        self.assertEqual(candidates(self.folder), [])

    def test_scope(self):
        for path in (self.folder.parent, "//server/share/PersistentDataPath/Log"):
            with self.assertRaises(ValueError):
                candidates(path)
        self.path.touch()
        with patch("game_log.stat.S_ISLNK", return_value=True):
            with self.assertRaises(ValueError):
                candidates(self.folder)

    def test_line_limit(self):
        self.path.write_bytes(b"x" * (4*1024*1024+1))
        with self.assertRaises(ValueError):
            candidates(self.folder)
