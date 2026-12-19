"""Read event times only. An event does not establish draw count or results."""
from datetime import datetime, timedelta
import os
from pathlib import Path
import re
import stat

_FILE = re.compile(r"MJLog_[0-9]{4}_[0-9]{4}_[0-9]{4}_[0-9]{2}\.log")
_TIME = re.compile(rb"^\[([0-9]{2}:[0-9]{2}:[0-9]{2})[.][0-9]{3}\]")
_SHOW = b"[SceneVisibility] UITag page=pageGachaShow, active=True,"
_RECEIVE = b"GachaManager:OnReceiveGacha(Int32, SCDoGachaRsp)"


def _events(stream, start):
    day = start.date()
    previous = start.strftime("%H:%M:%S").encode()
    remaining = 0
    limit = 4 * 1024 * 1024
    while line := stream.readline(limit+1):
        if len(line)>limit:
            raise ValueError("日志单行超过 4 MiB，已停止解析")
        stamp = _TIME.match(line)
        if stamp:
            remaining = 0
            clock = stamp[1]
            if clock[:2] > b"23" or clock[3:5] > b"59" or clock[6:] > b"59":
                continue
            if int(previous[:2]) - int(clock[:2]) > 12:
                if day == day.max:
                    return
                day += timedelta(days=1)
            previous = clock
            if _SHOW in line:
                remaining = 30
        elif remaining:
            remaining -= 1
            if _RECEIVE in line:
                yield f"{day} {previous.decode('ascii')}"
                remaining = 0


def _local_info(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("日志路径不支持链接、联接或云占位文件")
    return info


def candidates(folder):
    folder = Path(folder)
    if (not folder.is_absolute() or folder.as_posix().startswith("//")
            or ".." in folder.parts or folder.parts[-2:] != ("PersistentDataPath", "Log")):
        raise ValueError("请选择本机 PersistentDataPath/Log 目录")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) not in (2, 3, 6):
            raise ValueError("请选择本地磁盘上的日志目录")
    for part in [*reversed(folder.parents), folder]:
        if not stat.S_ISDIR(_local_info(part).st_mode):
            raise ValueError("日志路径必须为目录")
    times = set()
    for path in folder.iterdir():
        if not _FILE.fullmatch(path.name):
            continue
        try:
            start = datetime.strptime(path.name, "MJLog_%Y_%m%d_%H%M_%S.log")
        except ValueError:
            continue
        info = _local_info(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("只支持普通日志文件")
        with path.open("rb") as stream:
            times.update(_events(stream, start))
    return sorted(times)
