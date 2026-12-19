import unittest
from unittest.mock import Mock, patch
import game_window as gw


def _fake():
    return b"test"


def _hang():
    import time
    time.sleep(12)


def _error():
    raise ValueError("synthetic failure")


class WindowTests(unittest.TestCase):
    def test_visibility_and_identity(self):
        user,kernel=Mock(),Mock()
        user.IsIconic.return_value=True
        self.assertIsNone(gw._target(user,kernel,42))
        user.IsIconic.return_value=False
        user.IsWindowVisible.return_value=False
        self.assertIsNone(gw._target(user,kernel,42))
        kernel.OpenProcess.assert_not_called()
        user.IsWindowVisible.return_value=True
        def name(handle,flags,buffer,count):
            buffer.value=r"C:\Game\FakeAzurPromilia.exe"
            return True
        kernel.QueryFullProcessImageNameW.side_effect=name
        self.assertIsNone(gw._target(user,kernel,42))
        kernel.OpenProcess.assert_called_once_with(0x1000,False,0)
        kernel.CloseHandle.assert_called_once()

    def test_worker(self):
        before = set(gw.mp.active_children())
        self.assertEqual(gw._bounded_bitmap(_fake),b"test")
        with self.assertRaisesRegex(ValueError, "synthetic failure"):
            gw._bounded_bitmap(_error)
        with self.assertRaises(ValueError):
            gw._bounded_bitmap(_hang,timeout=0.2)
        self.assertFalse(set(gw.mp.active_children()) - before)

    @unittest.skipUnless(gw.os.name=="nt","Windows only")
    @patch("game_window._bounded_bitmap",return_value=b"synthetic")
    def test_memory_ocr(self,unused):
        for value in ("text",[],[{"time":"?"}],ValueError("OCR"),[{"time":"2026-12-24 12:00:00"}]):
            with patch("game_window.ocr.recognize_bitmap",side_effect=[value]) as read:
                if isinstance(value,list) and value and value[0]["time"]!="?":
                    self.assertEqual(gw.capture(),value)
                else:
                    with self.assertRaises(ValueError):
                        gw.capture()
                read.assert_called_once_with(b"synthetic")

    def test_pages(self):
        pages=[]
        page=[dict(time="2026-12-17 10:00:00",pool="甲")]
        gw.append_page(pages,page)
        for other in [page,[dict(page[0],pool="乙")],[dict(page[0],time="2026-12-18 10:00:00")]]:
            with self.assertRaises(ValueError):
                gw.append_page(pages,other)
        self.assertEqual(len(pages),1)
