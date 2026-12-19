import hashlib
from threading import Event
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import updater as u


class UpdateTests(unittest.TestCase):
    def setUp(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("PromiliaDraws.exe", b"MZ-test")
            z.writestr("../outside", b"ignore")
        self.raw = buf.getvalue()
        self.asset = dict(name="PromiliaDraws-1.10.0-win64-art.zip", state="uploaded",
                          digest="sha256:"+hashlib.sha256(self.raw).hexdigest(), size=len(self.raw))
        self.release = dict(tag_name="v1.10.0", draft=False, prerelease=False, assets=[self.asset])

    def test_channel(self):
        with self.assertRaises(ValueError):
            u.select(self.release, "lite")
        self.release["tag_name"] = "v"+u.VERSION
        self.assertIsNone(u.select(self.release))
        self.release["prerelease"] = True
        with self.assertRaises(ValueError):
            u.select(self.release)

    def test_stage(self):
        info = u.select(self.release, "art")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"app"
            folder.mkdir()
            with patch.object(u, "fetch", return_value=io.BytesIO(self.raw)):
                self.assertEqual(u.stage(u.download(info, Event()), folder)[0].read_bytes(), b"MZ-test")
            self.assertFalse((folder.parent/"outside").exists())
            for bad in (self.raw[:-1], self.raw+b"x", b"0"*len(self.raw)):
                with patch.object(u, "fetch", return_value=io.BytesIO(bad)), self.assertRaises(ValueError):
                    u.download(info, Event())
            self.assertEqual(len(list(folder.iterdir())), 1)

    def test_invalid_digest(self):
        self.asset["digest"] = None
        with self.assertRaises(ValueError):
            u.select(self.release, "art")

    def test_redirect(self):
        for url in ("http://github.com", "https://github.com.evil.example", "https://localhost"):
            with self.assertRaises(ValueError):
                u.Redirect().redirect_request(None,None,None,None,None,url)
