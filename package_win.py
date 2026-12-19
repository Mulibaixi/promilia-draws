from pathlib import Path
import subprocess
import sys
import zipfile
import updater
from portraits import KEYS

def build(edition):
    out = Path("dist")/edition
    extra = []
    if edition == "art":
        subprocess.run([sys.executable, "generate_art.py"], check=True)
        extra = ["--add-data","sky.png:."]
        for key in KEYS.values():
            extra.extend(["--add-data",f"build/art/portraits/{key}.png:portraits"])
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed",
                    "--exclude-module","setuptools","--exclude-module","pkg_resources",
                    "--exclude-module","numpy","--exclude-module","scipy","--exclude-module","matplotlib",
                    "--icon","compass.ico","--add-data","compass.ico:.","--add-data","compass.png:.",
                    "--distpath",str(out),"--workpath",f"build/{edition}work",
                    *extra,"--name","PromiliaDraws","app.py"],check=True)
    target = out.parent/f"PromiliaDraws-{updater.VERSION}-win64-{edition}.zip"
    with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
        z.write(out/"PromiliaDraws.exe","PromiliaDraws.exe")
        for name in ("LICENSE","README.md","ART.md","SOURCES.md","SYNC.md","example.json","star-example.json"):
            z.write(name)
        for name in ("LICENSE_PYTHON","Pillow","PyInstaller","Tcl","Tk"):
            z.write(f"licenses/{name}.txt",f"licenses/{name}.txt")
    with zipfile.ZipFile(target) as z:
        if z.testzip():
            raise ValueError("ZIP 校验失败")

if __name__ == "__main__":
    for edition in ("lite","art"):
        build(edition)
