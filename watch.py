"""Poll one user-selected local JSON file. No Tk access from the worker."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import os
import stat

import core


class Watcher:
    def __init__(self, db, path):
        self.db = db
        self.path = Path(path)
        if (str(path).replace("\\", "/").startswith("//") or
                self.path.suffix.lower() != ".json" or not self.path.is_absolute()
                or ".." in self.path.parts):
            raise ValueError("请选择本地 JSON 文件，不支持网络路径")
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.pending = self.signature = self.done = self.digest = self.error = None
        self.stopped = False

    def stop(self):
        """Stop scheduling. A transaction already underway may finish."""
        self.stopped = True
        self.executor.shutdown(wait=False, cancel_futures=True)

    def poll(self):
        if self.stopped or (self.pending and not self.pending.done()):
            return None
        previous = self.pending
        self.pending = self.executor.submit(self._check)
        if previous:
            try:
                result = previous.result()
            except Exception as exc:
                if self.error != str(exc):
                    self.error = str(exc)
                    raise ValueError(self.error) from exc
            else:
                self.error = None
                return result

    def _signature(self):
        if os.name == "nt":
            import ctypes
            if ctypes.windll.kernel32.GetDriveTypeW(self.path.anchor) not in (2, 3, 6):
                raise ValueError("请选择本地磁盘上的 JSON 文件")
        for part in [*reversed(self.path.parents), self.path]:
            info = part.lstat()
            if (stat.S_ISLNK(info.st_mode) or
                    getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError("自动获取不支持链接、联接或云占位文件")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("请选择普通 JSON 文件")
        return info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino

    def _check(self):
        signature = self._signature()
        if signature != self.signature:
            self.signature = signature
            return
        if signature == self.done:
            return
        with self.path.open("rb") as stream:
            data = stream.read(core.MAX_BYTES + 1)
        if self.stopped or self._signature() != signature:
            return
        digest = hashlib.sha256(data).digest()
        if digest == self.digest:
            self.done = signature
            return
        try:
            result = core.import_bytes(self.db, data)
        except ValueError:
            self.done = signature
            raise
        self.done, self.digest = signature, digest
        return result
