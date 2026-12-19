"""Opt-in GitHub Releases updater for portable Windows builds."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.parse
import zipfile

VERSION = "0.7.0"
REPO = "Mulibaixi/promilia-draws"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases"
ART = Path(__file__).with_name("sky.png").exists()
EDITION = "art" if ART else "lite"
FROZEN = getattr(sys, "frozen", False) and sys.platform == "win32"
LIMIT = 96 * 1024**2


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        if url.scheme != "https" or url.netloc not in (
                "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"):
            raise ValueError("更新地址异常")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    return urllib.request.build_opener(Redirect()).open(url, timeout=15)


def select(data, edition=EDITION):
    tag = data["tag_name"]
    if not re.fullmatch(r"v\d{1,5}\.\d{1,5}\.\d{1,5}", tag, re.ASCII) or data["draft"] or data["prerelease"]:
        raise ValueError("无法识别稳定版本")
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, VERSION.split("."))):
        return None
    name = f"PromiliaDraws-{version}-win64-{edition}.zip"
    for asset in data["assets"]:
        if asset["name"] == name and asset["state"] == "uploaded":
            digest = asset.get("digest") or ""
            if re.fullmatch("sha256:[a-f0-9]{64}", digest) and 0 < asset["size"] <= LIMIT:
                return version, f"{PAGE}/download/{tag}/{name}", digest[7:], asset["size"]
    raise ValueError("未找到带校验值的同版安装包")


def latest():
    with fetch(API) as response:
        return select(json.loads(response.read(1024**2)))


def download(info, cancelled):
    deadline = time.monotonic() + 120
    _, url, digest, size = info
    with tempfile.TemporaryFile() as archive, fetch(url) as response:
        h = hashlib.sha256()
        while block := response.read1(256 * 1024):
            if cancelled.is_set() or time.monotonic() > deadline:
                raise TimeoutError
            if archive.tell() + len(block) > size:
                raise ValueError("下载过大")
            archive.write(block)
            h.update(block)
        if archive.tell() != size or h.hexdigest() != digest:
            raise ValueError("下载校验失败")
        with zipfile.ZipFile(archive) as package:
            entry = package.getinfo("PromiliaDraws.exe")
            if not 0 < entry.file_size <= LIMIT:
                raise ValueError("程序大小异常")
            binary = package.read(entry)
            if not binary.startswith(b"MZ"):
                raise ValueError("程序格式异常")
            return binary


def stage(binary, folder):
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".new", delete=False) as f:
        path = Path(f.name)
        try:
            f.write(binary)
            f.flush()
        except OSError:
            f.close()
            path.unlink(missing_ok=True)
            raise
    return path, hashlib.sha256(binary).hexdigest()


# The one-file PyInstaller parent may keep the executable locked briefly.
REPLACE = """
$ErrorActionPreference='Stop'
try { [Diagnostics.Process]::GetProcessById([int]$env:PD_PID).WaitForExit() } catch {}
$sha=[Security.Cryptography.SHA256]::Create()
for ($i=0; $i -lt 60; $i++) {
    try {
        $stream=[IO.File]::OpenRead($env:PD_NEW)
        try { $hash=[BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
        finally { $stream.Dispose() }
        if ($hash -ne $env:PD_HASH) { break }
        [IO.File]::Replace($env:PD_NEW,$env:PD_APP,$env:PD_BACKUP)
        exit 0
    } catch { Start-Sleep -Milliseconds 500 }
}
Add-Type -AssemblyName PresentationFramework
[void][System.Windows.MessageBox]::Show('Update failed. Please download the release manually.')
exit 1
"""


def install(staged, exe, pid):
    path, digest = staged
    env = dict(os.environ, PD_NEW=str(path), PD_HASH=digest, PD_APP=str(exe),
               PD_BACKUP=str(exe)+".bak", PD_PID=str(pid))
    powershell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-Command", REPLACE],
                            env=env, creationflags=subprocess.CREATE_NO_WINDOW)
