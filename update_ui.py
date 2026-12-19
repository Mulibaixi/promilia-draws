from pathlib import Path
import sys
import os
from concurrent.futures import Future
from threading import Thread, Event
import tkinter as tk
from tkinter import messagebox
import updater


def background(func, *args):
    result = Future()
    def run():
        try:
            result.set_result(func(*args))
        except Exception as error:
            result.set_exception(error)
    Thread(target=run, daemon=True).start()
    return result


class Updates:
    def __init__(self, app, banner, folder):
        self.app = app
        self.flag = folder / ("auto-" + updater.EDITION)
        self.auto = tk.BooleanVar(value=updater.FROZEN and self.flag.is_file())
        self.cancelled = Event()
        self.busy = False
        self.pending = None
        self.button = tk.Menubutton(banner, text="版本更新 ▾", cursor="hand2",
                                    bg="#eef7ff", fg="#205a81", padx=10, pady=5)
        self.button.place(relx=1, x=-20, y=16, anchor="ne")
        menu = tk.Menu(self.button, tearoff=False)
        self.button.config(menu=menu)
        edition = "美术版" if updater.ART else "轻量版"
        menu.add_command(label=f"{edition}  v{updater.VERSION}", state="disabled")
        menu.add_command(label="检查更新（连接 GitHub）", command=self.check)
        if updater.FROZEN:
            menu.add_checkbutton(label="启动时自动更新", variable=self.auto, command=self.toggle)
            menu.add_command(label="取消本次更新", command=self.cancel)
        if self.auto.get():
            app.root.after(1500, lambda: self.auto.get() and self.check(True))

    def cancel(self):
        self.cancelled.set()
        self.busy = False
        if self.pending:
            self.pending[0].unlink(missing_ok=True)
            self.pending = None
        self.button.config(text="版本更新 ▾")

    def toggle(self):
        if self.auto.get():
            if not messagebox.askokcancel("开启自动更新",
                    "每次启动将连接 GitHub 和其下载服务，自动下载同版稳定包，校验后在退出时替换程序。不会上传账号或记录。"):
                self.auto.set(False)
                return
            try:
                self.flag.touch()
            except OSError:
                self.auto.set(False)
                raise
        else:
            try:
                self.flag.unlink(missing_ok=True)
            except OSError:
                self.auto.set(True)
                raise
            self.cancel()

    def check(self, automatic=False):
        if self.pending or self.busy:
            return
        self.cancelled = cancelled = Event()
        self.busy = True
        self.button.config(text="正在检查…")

        def receive(info):
            if not info:
                self.button.config(text="版本更新 ▾")
                if not automatic:
                    messagebox.showinfo("版本更新", "当前已是最新稳定版。")
                return
            title = "发现新版本 v" + info[0]
            self.button.config(text=title+" ▾")
            if not updater.FROZEN:
                messagebox.showinfo(title, "源码运行请手动更新\n" + updater.PAGE)
                return
            if automatic and not self.auto.get():
                return
            if not automatic and not messagebox.askokcancel(title,
                    f"从 GitHub 下载同版更新（{info[3]/1048576:.1f} MiB）？\n退出程序时自动安装，下次启动生效。"):
                return
            self.busy = True
            self.button.config(text="正在下载…")
            poll(background(updater.download, info, cancelled), ready)

        def ready(binary):
            self.pending = updater.stage(binary, Path(sys.executable).parent)
            self.button.config(text="退出时更新 ▾")

        def poll(task, callback):
            if cancelled.is_set():
                return
            if not task.done():
                self.app.root.after(150, poll, task, callback)
                return
            self.busy = False
            try:
                callback(task.result())
            except Exception:
                self.button.config(text="更新失败 · 重试 ▾")
                if not automatic:
                    messagebox.showerror("更新失败", "请检查网络、安装目录写入权限和版本发布状态。\n"+updater.PAGE)
                return
        poll(background(updater.latest), receive)

    def closing(self):
        self.cancelled.set()
        if self.pending:
            try:
                updater.install(self.pending, Path(sys.executable), os.getpid())
            except OSError:
                messagebox.showerror("更新失败", "无法启动安装，请手动下载。")
                self.pending[0].unlink(missing_ok=True)
        return True
