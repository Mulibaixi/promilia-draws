"""One-shot local OCR of a visible game client. Never capture the desktop."""
import ctypes as ct
from ctypes import wintypes as w
import multiprocessing as mp
import os
from pathlib import PureWindowsPath
import struct

import ocr


def _target(user, kernel, hwnd):
    if not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
        return None
    pid = w.DWORD()
    if not user.GetWindowThreadProcessId(hwnd, ct.byref(pid)):
        return None
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        name = ct.create_unicode_buffer(32768)
        count = w.DWORD(len(name))
        if not kernel.QueryFullProcessImageNameW(handle, 0, name, ct.byref(count)):
            return None
        if PureWindowsPath(name.value).name.lower() == "azurpromilia.exe":
            return pid.value
    finally:
        kernel.CloseHandle(handle)


def _bitmap():
    if os.name != "nt":
        raise ValueError("仅支持 Windows 窗口识别")
    user, kernel, gdi = (ct.WinDLL(n) for n in ("user32","kernel32","gdi32"))
    callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    ptr = ct.c_void_p
    for fn, result, args in (
        (user.EnumWindows,w.BOOL,[callback,w.LPARAM]),
        (user.IsWindowVisible,w.BOOL,[w.HWND]),
        (user.IsIconic,w.BOOL,[w.HWND]),
        (user.GetWindowThreadProcessId,w.DWORD,[w.HWND,ptr]),
        (kernel.OpenProcess,w.HANDLE,[w.DWORD,w.BOOL,w.DWORD]),
        (kernel.QueryFullProcessImageNameW,w.BOOL,[w.HANDLE,w.DWORD,w.LPWSTR,ptr]),
        (kernel.CloseHandle,w.BOOL,[w.HANDLE]),
        (user.GetClientRect,w.BOOL,[w.HWND,ptr]),
        (gdi.CreateCompatibleDC,w.HDC,[w.HDC]),
        (gdi.CreateDIBSection,ptr,[w.HDC,ptr,w.UINT,ptr,w.HANDLE,w.DWORD]),
        (gdi.SelectObject,ptr,[w.HDC,ptr]),
        (gdi.DeleteObject,w.BOOL,[ptr]),
        (gdi.DeleteDC,w.BOOL,[w.HDC]),
        (user.PrintWindow,w.BOOL,[w.HWND,w.HDC,w.UINT]),
    ):
        fn.restype, fn.argtypes = result, args

    windows = []

    @callback
    def collect(hwnd, _):
        pid = _target(user,kernel,hwnd)
        if pid:
            windows.append((hwnd,pid))
        return True

    if not user.EnumWindows(collect,0) or len(windows)!=1:
        raise ValueError("请仅打开一个可见且未最小化的蓝原游戏窗口，或改为导入截图")
    hwnd,pid = windows[0]
    rect = w.RECT()
    if not user.GetClientRect(hwnd,ct.byref(rect)):
        raise ValueError("无法读取游戏窗口尺寸")
    width,height = rect.right,rect.bottom
    # Windows compositor requires a 32-bit target on some systems.
    size = width*height*4
    if min(width,height)<=0 or size+54>32*1024*1024:
        raise ValueError("游戏窗口尺寸不适合识别，请改用裁剪后的截图")
    info = struct.pack("<IiiHHIIiiII",40,width,height,1,32,0,size,0,0,0,0)
    pixels = ptr()
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        raise ValueError("无法创建图像缓冲")
    bmp = None
    try:
        bmp = gdi.CreateDIBSection(dc,ct.create_string_buffer(info),0,ct.byref(pixels),None,0)
        if not bmp or not pixels or not gdi.SelectObject(dc,bmp):
            raise ValueError("无法初始化窗口图像")
        if _target(user,kernel,hwnd)!=pid or not user.PrintWindow(hwnd,dc,3):
            # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            raise ValueError("游戏窗口无法提供图像，请改为导入截图")
        if not gdi.GdiFlush() or _target(user,kernel,hwnd)!=pid:
            raise ValueError("窗口状态发生变化，请重试")
        return struct.pack("<2sIHHI",b"BM",54+size,0,0,54)+info+ct.string_at(pixels,size)
    finally:
        gdi.DeleteDC(dc)
        if bmp:
            gdi.DeleteObject(bmp)


def _render(sender, renderer):
    with sender:
        try:
            image = renderer()
        except Exception as exc:
            sender.send_bytes((str(exc) or "截图失败").encode("utf8"))
        else:
            sender.send_bytes(b"")
            sender.send_bytes(image)


def _bounded_bitmap(renderer, timeout=8):
    # PrintWindow is synchronous and can hang when the target stops responding.
    ctx = mp.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    child = ctx.Process(target=_render, args=(sender,renderer), daemon=True)
    try:
        child.start()
        sender.close()
        if not receiver.poll(timeout):
            raise ValueError("游戏窗口 8 秒内未响应，请改用手动截图")
        error = receiver.recv_bytes()
        if error:
            raise ValueError(error.decode("utf8"))
        return receiver.recv_bytes(32*1024*1024)
    except (EOFError,OSError) as exc:
        raise ValueError("截图进程异常退出，请改用手动截图") from exc
    finally:
        receiver.close()
        sender.close()
        if child.pid is not None:
            child.join(0.1)
            if child.is_alive():
                child.terminate()
                child.join()
        child.close()


def capture():
    if os.name != "nt":
        raise ValueError("仅支持 Windows 窗口识别")
    image = _bounded_bitmap(_bitmap)
    rows = ocr.recognize_bitmap(image)
    if not isinstance(rows,list) or not rows or not any(r.get("time") not in ("?",None,"") for r in rows):
        raise ValueError("未识别到观测历史表格，请打开历史记录页或手动导入截图")
    return rows


def append_page(pages, rows):
    """Accept a single banner, newest page first. Never silently merge identical pages."""
    if not rows or len({r["pool"] for r in rows})!=1 or rows[0]["pool"] in ("", "?"):
        raise ValueError("未能确认同一活动池，请按卡池分别导入截图")
    if pages and rows[0]["pool"]!=pages[0][0]["pool"]:
        raise ValueError("本页卡池与前页不同")
    if rows in pages:
        raise ValueError("该页与之前内容完全相同，无法确认是否重复")
    times=[r["time"] for page in [*pages,rows] for r in page if r["time"]!="?"]
    if times!=sorted(times,reverse=True):
        raise ValueError("时间顺序异常，请从最新一页开始逐页读取")
    pages.append(rows)
