"""Account-local supplements for rewards and banners missing from the bundled catalog."""
import tkinter as tk
from tkinter import ttk, messagebox

import core
import starview
from dashboard import BG, BLUE, INK, MUTED


def show(root, db, account, font, refresh):
    groups = starview.supplements(account)
    if not groups:
        messagebox.showinfo("本地补录", "当前账号没有可补录的编号。仅支持未收录卡池和类型明确的未收录奖励。", parent=root)
        return
    win = tk.Toplevel(root, bg=BG, padx=20, pady=16)
    win.title("星图  ·  本地补录")
    win.transient(root)
    win.grab_set()

    def label(text, size=10, color=INK):
        widget = tk.Label(win, text=text, bg=BG, fg=color, font=(font, size))
        widget.pack(anchor="w", pady=4)
        return widget

    label("补录当前账号的图鉴与卡池", 14)
    label("请对照游戏历史核实。本地设置适用于此账号所有同类型、同编号的记录。", 9, MUTED)
    keys = list(groups)
    options = []
    for (kind, code), rows in groups.items():
        state = "已补录" if kind in rows[0]["local"] else "待补录"
        options.append(f"{state}    {kind}  #{code}    ·    {len(rows)} 条记录")
    selector = ttk.Combobox(win, state="readonly", values=options, width=52, font=(font, 10))
    selector.pack(fill="x", pady=6)
    example = label("", 9, BLUE)
    label("游戏内名称")
    name = ttk.Entry(win, font=(font, 11))
    name.pack(fill="x")
    label("奖励星级   ·   卡池无需选择")
    stars = ttk.Combobox(win, state="readonly", values=(1, 2, 3, 4, 5), font=(font, 10))
    stars.pack(fill="x")
    label("补录可能改变整批十连和出金统计。不会改写原始记录或解除其他待核状态。", 9, MUTED)
    footer = tk.Frame(win, bg=BG)
    footer.pack(fill="x", pady=(12, 0))

    def choose(_=None):
        key = keys[selector.current()]
        kind, code = key
        row = groups[key][0]
        edited = kind in row["local"]
        pool = kind == "卡池"
        description = row["category"] if pool else row["pool"]
        example.config(text=f"最近一条    {row['time'] or '时间待核'}    ·    {description[:24]}")
        name.delete(0, "end")
        if edited:
            name.insert(0, row["pool"].removesuffix(f" · #{code}") if pool else row["name"])
        stars.set(row["rarity"] if edited and not pool else "")
        stars.config(state="disabled" if pool else "readonly")
        undo.config(state="normal" if edited else "disabled")

    def submit(clear=False):
        kind, code = keys[selector.current()]
        value = None if clear else name.get().strip()
        rarity = None if clear or not stars.get() else int(stars.get())
        if not clear and (not value or (kind != "卡池" and not rarity)):
            messagebox.showerror("资料不全", "请填写名称并选择奖励星级。", parent=win)
            return
        action = "撤销补录" if clear else value + (f"（{rarity} 星）" if rarity else "")
        if not messagebox.askokcancel("核对本地补录", f"{kind}  #{code}    →    {action}\n\n"
                                      "当前账号下相同编号的相关记录将重新统计。", parent=win):
            return
        uid = account[0]["raw"]["uid"]
        core.set_note(db, uid, kind, code, value, rarity)
        win.destroy()
        refresh()

    def button(text, command, side):
        control = tk.Button(footer, text=text, font=(font, 10), relief="flat", cursor="hand2",
                            bg=BLUE if side == "right" else "white", fg="white" if side == "right" else BLUE,
                            padx=12, pady=5, command=command)
        control.pack(side=side)
        return control

    undo = button("撤销这项补录", lambda: submit(True), "left")
    button("保存并重新统计", submit, "right")
    selector.bind("<<ComboboxSelected>>", choose)
    selector.current(next((i for i, option in enumerate(options) if option.startswith("待补录")), 0))
    choose()
    name.focus_set()
