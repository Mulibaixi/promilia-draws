"""Offline Windows OCR. Returns editable text only, never writes records."""
import json
import os
from pathlib import Path
import re
import subprocess
import unicodedata


# The file name is data in the child environment, never interpolated as code.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation?1'
} | Select-Object -First 1
function Await-Operation($Op, $Type) {
    $task = $asTask.MakeGenericMethod($Type).Invoke($null, @($Op))
    $task.GetAwaiter().GetResult()
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('zh-Hans-CN'))
if (!$engine) { exit 2 }
if ($env:PROMILIA_IMAGE) {
    $file = Await-Operation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PROMILIA_IMAGE)) ([Windows.Storage.StorageFile])
    $stream = Await-Operation ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
} else {
    $memory = [System.IO.MemoryStream]::new()
    [Console]::OpenStandardInput().CopyTo($memory)
    $memory.Position = 0
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
}
$decoder = Await-Operation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$limit = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
if ($decoder.PixelWidth -gt $limit -or $decoder.PixelHeight -gt $limit) { exit 3 }
# Small glyphs (especially 3 vs 5) benefit from interpolation.
if ($decoder.PixelWidth -lt 1800 -and [Math]::Max($decoder.PixelWidth,$decoder.PixelHeight)*2 -le $limit) {
    $t = [Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::new()
    if (!$env:PROMILIA_IMAGE) { $t.InterpolationMode = [Windows.Graphics.Imaging.BitmapInterpolationMode]::Cubic }
    $t.ScaledWidth = $decoder.PixelWidth * 2
    $t.ScaledHeight = $decoder.PixelHeight * 2
    $op = $decoder.GetSoftwareBitmapAsync($decoder.BitmapPixelFormat, $decoder.BitmapAlphaMode, $t, [Windows.Graphics.Imaging.ExifOrientationMode]::IgnoreExifOrientation, [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage)
} else {
    $op = $decoder.GetSoftwareBitmapAsync()
}
$bitmap = Await-Operation $op ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await-Operation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$words = @(foreach ($line in $result.Lines) {
    foreach ($word in $line.Words) {
        $r = $word.BoundingRect
        [pscustomobject]@{x=$r.X; y=$r.Y+$r.Height/2; h=$r.Height; text=$word.Text}
    }
})
ConvertTo-Json -InputObject $words -Compress
"""


def _format(line):
    text = unicodedata.normalize("NFKC", line)
    date = re.search(r"(20\d\d)\s*[./年一—-]\s*(\d{1,2})\s*[./月一—-]\s*(\d{1,2})"
                     r"(?:\s*日\s*|\s+)(\d{1,2})\s*:\s*(\d\d)\s*:\s*(\d\d)", text)
    if not date:
        return line
    y, m, d, hr, minute, sec = date.groups()
    name = (text[:date.start()] + text[date.end():]).replace(" ", "")
    stars = re.search(r"([1-5一二三四五])星|★{1,5}", name)
    rarity = "?"
    if stars:
        rarity = (stars[1].translate(str.maketrans("一二三四五", "12345"))
                  if stars[1] else str(len(stars[0])))
        name = name[:stars.start()] + name[stars.end():]
    return f"? {y}-{m:0>2}-{d:0>2} {hr:0>2}:{minute}:{sec} {rarity} ? {name or '?'}"


def _table(lines):
    # Use the column headers, not absolute pixels or the sidebar's pool labels.
    for i, line in enumerate(lines):
        chars = [(c,w["x"]) for w in line for c in w["text"] if not c.isspace()]
        header = "".join(c for c,_ in chars)
        match = re.search(r"(类型)(名称)(卡池).{0,3}(抽卡)",header)
        if match:
            x = [chars[match.start(k)][1] for k in range(1,5)]
            break
    else:
        return None
    left = x[0] - (x[1]-x[0])*.4
    edges = [(a+b)/2 for a,b in zip(x,x[1:])]
    records = []
    for words in lines[i+1:]:
        cells = [""]*4
        for word in words:
            if word["x"] >= left:
                col = sum(word["x"] >= edge for edge in edges)
                cells[col] += unicodedata.normalize("NFKC",word["text"]).strip()
        kind, item, pool, stamp = cells
        if not any(cells) or (not kind and not stamp and not item and re.fullmatch(r".{0,2}\d{1,3}.{0,2}",pool)):
            continue
        date = re.fullmatch(r"(20\d\d)[一·./—-](\d\d)[一·./—-](\d\d)(\d\d):(\d\d)(?::(\d\d))?",stamp.replace(" ",""))
        if item.endswith("星") and pool.startswith(")"):
            item+=")"
            pool=pool[1:]
        stars = re.fullmatch(r"(.+)\(([1-5])星\)",item)
        time = "?"
        if date:
            y,m,d,h,minute,sec = date.groups()
            time = f"{y}-{m}-{d} {h}:{minute}:{sec or '00'}"
        name = stars[1] if stars else item or "?"
        if not date and stamp:
            name += " "+stamp
        records.append(dict(kind=kind if kind in ("角色","灵子") else "?",
                            name=name, pool=pool or "?", time=time,
                            rarity=int(stars[2]) if stars else "?"))
    return records


def _rows(words):
    groups = []
    for word in sorted(words, key=lambda w: w["y"]):
        if not groups or word["y"] - groups[-1][0]["y"] > max(word["h"], groups[-1][0]["h"]) * .6:
            groups.append([])
        groups[-1].append(word)
    lines = [sorted(group,key=lambda w:w["x"]) for group in groups]
    table = _table(lines)
    if table is not None:
        return table
    return "\n".join(_format(" ".join(w["text"] for w in line)) for line in lines)


def recognize(path):
    if os.name != "nt":
        raise ValueError("截图识别仅支持 Windows")
    image = Path(path).absolute()
    if image.drive.startswith("\\\\") or image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp"}:
        raise ValueError("请选择本地 PNG、JPG 或 BMP 截图")
    import ctypes
    import stat
    if ctypes.windll.kernel32.GetDriveTypeW(image.anchor) not in (2, 3, 6):
        raise ValueError("请选择本地磁盘上的截图")
    for part in [*reversed(image.parents), image]:
        if part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("截图识别不支持链接、联接或云占位文件")
    if not image.is_file() or image.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("请选择不超过 32 MiB 的截图")
    return _run(str(image),None)


def recognize_bitmap(bitmap):
    if not bitmap.startswith(b"BM") or len(bitmap)>32*1024*1024:
        raise ValueError("窗口图像无效")
    return _run("",bitmap)


def _run(filename,bitmap):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
                                env=dict(os.environ, PROMILIA_IMAGE=filename),input=bitmap,
                                capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("识别超时，请裁剪记录区域后重试") from exc
    if result.returncode == 2:
        raise ValueError("需要 Windows 简体中文 OCR 语言组件")
    if result.returncode == 3:
        raise ValueError("图片尺寸过大，请裁剪记录区域后重试")
    if result.returncode:
        raise ValueError("Windows OCR 未能读取截图，请检查图片格式与系统识别组件")
    rows = _rows(json.loads(result.stdout.decode("utf-8-sig")))
    if not rows:
        raise ValueError("没有识别到文字，请使用清晰的观测记录截图")
    return rows




def number_rows(text):
    """Repeatable local IDs when a complete second is supplied in draw order."""
    seen = {}
    numbered = set()
    result = []
    for line in text.splitlines():
        parts = line.split(maxsplit=3)
        existing = re.fullmatch(r"local-([0-9]{14})-([0-9]{4})", parts[0]) if parts else None
        if existing:
            stamp, index = existing.groups()
            if stamp in numbered and int(index) <= seen[stamp]:
                raise ValueError("同秒已有编号无法保留当前顺序，请核对该秒记录的 ID")
            seen[stamp] = max(seen.get(stamp, 0), int(index))
        elif len(parts)==4 and parts[0]=="?":
            stamp = parts[1].replace("-", "") + parts[2].replace(":", "")
            if not re.fullmatch(r"[0-9]{14}", stamp):
                raise ValueError("请先核对日期和时间")
            seen[stamp] = seen.get(stamp,0)+1
            if seen[stamp] > 9999:
                raise ValueError("同秒记录超出四位编号范围，请核对该秒记录的 ID")
            numbered.add(stamp)
            line = f"local-{stamp}-{seen[stamp]:04d} " + " ".join(parts[1:])
        result.append(line)
    return "\n".join(result)


def recognize_pages(paths):
    """Use page-number filenames to resolve ties, never infer pool from item type."""
    if len(paths)==1:
        return recognize(paths[0])
    import hashlib
    def page_key(path):
        return [int(x) if x.isdigit() else x.casefold()
                for x in re.split(r"([0-9]+)", Path(path).name)]
    seen = set()
    rows = []
    for path in sorted(paths,key=page_key):
        page = recognize(path)
        if not isinstance(page,list) or not page:
            raise ValueError(f"{Path(path).name} 未识别到表格，请单独校对。整批未保存。")
        with open(path,"rb") as file:
            digest = hashlib.sha256(file.read(32*1024*1024+1)).digest()
        if digest in seen:
            raise ValueError("选中了内容完全相同的截图，请去掉重复页。")
        seen.add(digest)
        rows.extend(page)
    if len({r["pool"] for r in rows})>1:
        raise ValueError("多页卡池名称不一致，请分池选择或逐页校对。")
    return sorted(rows,key=lambda row:row["time"],reverse=True)
