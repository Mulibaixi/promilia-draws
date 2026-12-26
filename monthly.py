"""Calendar of recorded draws, scoped to one account and the selected banners."""
import calendar
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from dashboard import BG, BLUE, INK, MUTED
import core


@dataclass
class Tally:
    draws: int = 0
    gold: int = 0
    pending: int = 0

    def add(self, row):
        if row.get("reason"):
            self.pending += 1
        else:
            self.draws += 1
            self.gold += row["rarity"] == 5


class Month:
    def __init__(self):
        self.total = Tally()
        self.days = defaultdict(Tally)
        self.banners = defaultdict(Tally)

    def add(self, row):
        self.total.add(row)
        self.days[int(row["time"][8:10])].add(row)
        self.banners[row["category"], row["pool"]].add(row)


def summarize(rows):
    months = defaultdict(Month)
    undated = 0
    for row in rows:
        if not row["time"]:
            undated += 1
        else:
            months[row["time"][:7]].add(row)
    return dict(sorted(months.items(), reverse=True)), undated


def export_summary(rows, path):
    """Export monthly totals only. Never include IDs or free-form user labels."""
    if Path(path).suffix.lower() != ".csv":
        raise ValueError("月报文件名须以 .csv 结尾")
    if len({row["uid"] for row in rows}) != 1:
        raise ValueError("请选择单个账号的记录")
    groups = defaultdict(Tally)
    for row in rows:
        category = row["category"]
        if category not in core.CATEGORIES:
            code = row.get("code", "")
            category = "未收录类别 " + code if code.isdecimal() else "未分类"
        groups[row["time"][:7] or "时间待核", category].add(row)
    with core.export_target(path) as target:
        writer = csv.writer(target)
        writer.writerow(("月份", "观测类别", "有效抽数", "五星次数", "待核行数"))
        for (month, category), count in sorted(groups.items()):
            writer.writerow((month, category, count.draws, count.gold, count.pending))


def render(parent, rows, font, selected, remember, details):
    months, undated = summarize(rows)

    def label(box, text, size=9, color=MUTED, bold=False):
        return tk.Label(box, text=text, bg=box["bg"], fg=color,
                        font=(font, size, "bold" if bold else "normal"))

    if not months:
        label(parent, f"{undated} 行时间待核，暂时无法归入月份。", 12).pack(expand=True)
        return

    note = "只列有记录的月份。抽数和五星不含待核行，空白日期无法判断是否抽过。"
    if undated:
        note += f"   另有 {undated} 行时间待核。"
    label(parent, note).pack(side="bottom", anchor="w", pady=(6, 0))
    body = tk.Frame(parent, bg=BG)
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=45, uniform="split")
    body.columnconfigure(1, weight=55, uniform="split")
    body.rowconfigure(0, weight=1)
    left = tk.Frame(body, bg=BG)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
    left.rowconfigure((1, 3), weight=1, uniform="table")
    left.columnconfigure(0, weight=1)
    label(left, "月度回顾", 12, INK, True).grid(row=0, sticky="w", pady=(0, 6))
    subtitle = label(left, "", 10, BLUE, True)
    subtitle.grid(row=2, sticky="w", pady=7)

    def table(index, titles, widths):
        box = tk.Frame(left, bg="white")
        box.grid(row=index, sticky="nsew")
        tree = ttk.Treeview(box, columns=titles, show="headings", height=1, selectmode="browse")
        for name, width in zip(titles, widths):
            tree.heading(name, text=name)
            tree.column(name, width=width, anchor="center")
        scroll = ttk.Scrollbar(box, command=tree.yview)
        scroll.pack(side="right", fill="y")
        tree.config(yscrollcommand=scroll.set)
        tree.pack(fill="both", expand=True)
        tree.tag_configure("alt", background="#f4f9fc")
        return tree

    timeline = table(1, ("月份", "抽卡天数", "抽数", "五星", "待核"), (86, 85, 55, 54, 54))
    pools = table(3, ("观测类别", "卡池名称", "抽数", "五星", "待核"), (85, 102, 48, 48, 48))
    for i, (key, month) in enumerate(months.items()):
        count = month.total
        active = sum(day.draws > 0 for day in month.days.values())
        timeline.insert("", "end", iid=key, tags=("alt" if i % 2 else "plain",),
                        values=(key, active, count.draws, count.gold, count.pending))

    right = tk.Frame(body, bg="white", padx=12, pady=10)
    right.grid(row=0, column=1, sticky="nsew")
    top = tk.Frame(right, bg="white")
    top.pack(fill="x")
    heading = label(top, "", 12, INK, True)
    heading.pack(side="left")
    current = selected if selected in months else next(iter(months))
    tk.Button(top, text="查看整月明细  ›", bg="#e7f5ff", fg=BLUE, relief="flat",
              cursor="hand2", font=(font, 9), command=lambda: details(current)).pack(side="right")
    tip = "金色为出金日，蓝色越深抽数越多。点击有记录的日期查看明细。"
    hint = label(right, tip)
    hint.pack(side="bottom", anchor="w", pady=(6, 0))
    chart = tk.Canvas(right, bg="white", highlightthickness=0, width=1, height=1)
    chart.pack(fill="both", expand=True, pady=(8, 0))

    def draw(_=None):
        chart.delete("all")
        chart.configure(cursor="")
        hint.configure(text=tip)
        days = months[current].days
        weeks = calendar.Calendar().monthdayscalendar(*map(int, current.split("-")))
        peak = max(day.draws for day in days.values()) or 1
        width = chart.winfo_width() / 7
        height = (chart.winfo_height() - 26) / len(weeks)
        for col, name in enumerate("一二三四五六日"):
            chart.create_text((col + .5)*width, 11, text=name, fill=MUTED, font=(font, 9))
        for week, dates in enumerate(weeks):
            for col, day in enumerate(dates):
                if not day:
                    continue
                x, y = col*width, 26+week*height
                tally = days.get(day)
                tag = f"d{day}"
                fill = "#f4f8fb"
                if tally:
                    fill = ("#ffedc6" if tally.gold else "#feeae4" if not tally.draws else
                            "#b3dcf6" if tally.draws / peak >= .5 else "#dff2fc")
                chart.create_rectangle(x+2, y+2, x+width-2, y+height-2, fill=fill, outline="", tags=tag)
                chart.create_text(x+6, y+4, text=day, anchor="nw", fill=INK if tally else MUTED,
                                  font=(font, 9), tags=tag)
                if not tally:
                    continue
                value = f"{tally.draws} 抽" if tally.draws else "待核"
                chart.create_text(x+width-6, y+height-4, text=value, anchor="se",
                                  fill="#945e12" if tally.gold else BLUE if tally.draws else "#97422c",
                                  font=(font, 9, "bold"), tags=tag)

    def point(event, open_day=False):
        tags = chart.gettags("current")
        day = int(tags[0][1:]) if tags and tags[0].startswith("d") else None
        tally = months[current].days.get(day)
        if not tally or event.type == tk.EventType.Leave:
            chart.configure(cursor="")
            hint.config(text=tip)
            return
        date = f"{current}-{day:02d}"
        if open_day:
            details(date)
            return
        chart.configure(cursor="hand2")
        hint.config(text=f"{date}    {tally.draws} 抽   ·   {tally.gold} 次五星   ·   {tally.pending} 行待核")

    def choose(_=None):
        nonlocal current
        if not timeline.selection():
            return
        current = timeline.selection()[0]
        remember(current)
        month = months[current]
        subtitle.config(text=current + "   /   各池记录")
        heading.config(text=f"{current}     {month.total.draws} 抽   ·   {month.total.gold} 金")
        pools.delete(*pools.get_children())
        ordered = sorted(month.banners.items(), key=lambda pair: -pair[1].draws)
        for i, ((category, pool), count) in enumerate(ordered):
            pools.insert("", "end", tags=("alt" if i % 2 else "plain",),
                         values=(category or "未分类", pool, count.draws, count.gold, count.pending))
        draw()

    timeline.selection_set(current)
    timeline.focus(current)
    timeline.see(current)
    timeline.bind("<<TreeviewSelect>>", choose)
    chart.bind("<Configure>", draw)
    chart.bind("<Motion>", point)
    chart.bind("<Leave>", point)
    chart.bind("<Button-1>", lambda event: point(event, True))
    choose()
