"""Frequency of resolved five-star distances, grouped by observation category."""
from collections import Counter, defaultdict
import tkinter as tk
import starview

from dashboard import ACCENTS, BG, BLUE, INK, MUTED, scoped_history
from labels import CATEGORY_NAMES


def samples(account, coverage, scope):
    category, banner = scope
    categories = list(CATEGORY_NAMES.values()) if category is None else [category]
    seen = Counter()
    pending = Counter()
    for row in account:
        cat = row["category"]
        if (category is None or cat == category) and (banner is None or row["pool"] == banner):
            if cat not in categories:
                categories.append(cat)
            seen[cat] += 1
            if row.get("reason"):
                pending[cat] += 1
    groups = {cat: Counter() for cat in categories}
    missing = defaultdict(Counter)
    # Resolve inherited progress before selecting the banner that awarded the item.
    for event in scoped_history(account, coverage, scope):
        row, distance = event.row, event.distance
        cat = row["category"]
        if distance is None:
            missing[cat][event.reason] += 1
        else:
            groups[cat][min(9, (distance-1)//10)] += 1
    result = []
    for cat, bins in groups.items():
        status = f"{sum(bins.values())} 段" if bins else "暂无五星"
        if missing[cat]:
            reasons = missing[cat]
            why = next(iter(reasons)) if len(reasons) == 1 else "多种原因"
            status = status + f" · {sum(reasons.values())} 段未知" if bins else why
        elif pending[cat]:
            status = status+" · 待核" if bins else "记录待核"
        elif not seen[cat]:
            code=next((str(k) for k,v in CATEGORY_NAMES.items() if v==cat),None)
            status = starview.empty_status(coverage, account[0]["uid"], code) if account else "未观测"
        result.append((cat or "未分类", bins, status))
    return result


def bar_values(counts, relative):
    """Normalize within one category, using only resolved distances."""
    if not relative or not counts:
        return counts
    total = sum(counts.values())
    return Counter({index: count / total for index, count in counts.items()})


def render(parent, account, coverage, scope, font, relative):
    groups = samples(account, coverage, scope)
    bins = [f"{10*i+1}–{10*i+10}" for i in range(9)]
    if any(count[9] for _,count,_ in groups):
        bins.append("91+")
    peak = max((max(count.values(),default=0) for _,count,_ in groups),default=0) or 1
    title = tk.Frame(parent,bg=BG)
    title.pack(fill="x",pady=(0,6))
    tk.Label(title,text="出金抽数分布",font=(font,14,"bold"),bg=BG,fg=INK).pack(side="left")
    tk.Checkbutton(title,text="按类别内占比显示",variable=relative,command=lambda:draw(),
                   font=(font,10),bg=BG,activebackground=BG,fg=INK).pack(side="right")
    hint = tk.Label(title,font=(font,9),bg=BG,fg=MUTED)
    hint.pack(side="right",padx=12)
    tk.Label(parent,text="仅统计可确定的区间，含可核对的首金。星图同类限定跨期衔接，按出金所在池归属。",
             bg=BG,fg=MUTED,font=(font,9)).pack(side="bottom",anchor="w",pady=(6,0))
    chart = tk.Canvas(parent,bg="white",highlightthickness=0)
    chart.pack(fill="both",expand=True)
    palette = dict(zip(CATEGORY_NAMES.values(),ACCENTS))

    def draw(event=None):
        percent = relative.get()
        hint.config(text="分母为该类别的已知间隔数" if percent else "横轴为抽数区间   ·   柱高为出现次数")
        chart.delete("all")
        width, height = chart.winfo_width(), chart.winfo_height()
        left = 155
        step = (width-left-15)/len(bins)
        stride = max(43,(height-38)/len(groups))
        def text(x,y,value,color=MUTED,anchor="center",size=9,weight="normal"):
            chart.create_text(x,y,text=value,anchor=anchor,font=(font,size,weight),fill=color)
        for j, name in enumerate(bins):
            text(left+step*(j+.5),18,name)
        for i,(category,counts,status) in enumerate(groups):
            top = 32+i*stride
            base = top+stride-6
            center = top+stride/2
            color = palette.get(category,BLUE)
            chart.create_line(14,top,width-14,top,fill="#e6eff5")
            text(18,center-10,category,INK,"w",10,"bold")
            text(18,center+10,status,MUTED,"w")
            if not counts:
                text((left+width)/2,center,"—",MUTED)
                continue
            values = bar_values(counts, percent)
            for j in range(len(bins)):
                x = left+step*(j+.5)
                length = (stride-28)*values[j]/(1 if percent else peak)
                half = min(30,step*.31)
                chart.create_rectangle(x-half,base-max(length,2),x+half,base,
                                       fill=color if counts[j] else "#e6eff5",outline="")
                if counts[j]:
                    value = f"{values[j]:.1%}" if percent else counts[j]
                    text(x,base-length-10,value,INK,size=9 if percent else 10,weight="bold")
        chart.config(scrollregion=(0,0,width,32+stride*len(groups)))

    chart.bind("<Configure>",draw)
    chart.bind("<MouseWheel>",lambda event:chart.yview_scroll(-1 if event.delta>0 else 1,"units"))
