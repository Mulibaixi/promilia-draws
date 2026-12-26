"""Display statistics. Never join distinct observation categories."""
from collections import Counter, defaultdict
from typing import NamedTuple
import tkinter as tk
from tkinter import ttk
import starview
import portraits
from labels import CATEGORY_NAMES

INK,BLUE,MUTED,BG = "#203b53","#216c99","#567289","#edf5fa"
ACCENTS=("#268cc1","#8274c5","#40a69d","#db9e49","#7396cd")


def _progress_key(row):
    # Only the two limited observation categories share progress across banners.
    if "raw" in row:
        pool = None if row["code"] in ("1", "2") else row["raw"]["pool_id"]
        return row["uid"], row["code"], pool
    return row["uid"], row["category"], row["pool"]


class GoldEvent(NamedTuple):
    row: dict
    distance: int | None
    initial: bool
    reason: str

    @property
    def label(self):
        if self.distance is None:
            return self.reason
        return ("首金 " if self.initial else "") + str(self.distance)


def history(rows,coverage):
    groups=defaultdict(list)
    for row in rows:
        groups[_progress_key(row)].append(row)
    events=[]
    for group in groups.values():
        first=group[0]
        source="raw" in first
        complete = coverage.get((first["uid"],first["code"]),{}).get("complete") if source else None
        issue = starview.uncertainty_reason(group) if source else ""
        if complete is False:
            issue = "分页未完成"
        previous=0
        for i,row in enumerate(group,1):
            if row["rarity"]!=5 or row.get("reason"):
                continue
            reason = issue
            if not reason and not previous and not complete:
                reason = "分页未知" if source else "起点未知"
            events.append(GoldEvent(row, None if reason else i-previous, not previous, reason))
            previous=i
    # A ten-pull shares one timestamp. Show its later rewards first, like the detail list.
    return sorted(reversed(events),key=lambda e:e.row["time"],reverse=True)


def trailing(rows,coverage):
    if not rows or "raw" not in rows[0] or rows[0]["category"]=="新手观测":
        return None
    if len({_progress_key(row) for row in rows}) != 1:
        return None
    if starview.uncertain(rows):
        return None
    if not all(coverage.get((r["uid"],r["code"]),{}).get("complete") for r in rows):
        return None
    return next((i for i,r in enumerate(reversed(rows)) if r["rarity"]==5),None)


def scoped_history(account,coverage,scope):
    events=history(account,coverage)
    return [e for e in events
            if (scope[0] is None or e.row["category"]==scope[0])
            and (scope[1] is None or e.row["pool"]==scope[1])]


def page_counts(rows, coverage, scope):
    uid = rows[0]["uid"]
    codes = {r["code"] for r in rows}
    if scope[0] is None:
        codes.update(str(c) for c in CATEGORY_NAMES)
        codes.update(code for owner,code in coverage if owner == uid)
    complete = sum(bool(coverage.get((uid,c),{}).get("complete")) for c in codes)
    return complete, len(codes)


def overview(parent,rows,account,coverage,font,jump,details,scope,supplement=None):
    star="raw" in rows[0]
    valid=[r for r in rows if not r.get("reason")]
    events=scoped_history(account,coverage,scope)
    counts=Counter(r["rarity"] for r in valid)
    total=len(valid)
    distances=[e.distance for e in events if e.distance is not None]
    first=any(e.distance and e.initial for e in events)
    def txt(box,text,size=10,color=INK,bold=False,**kwargs):
        return tk.Label(box,text=text,font=(font,size,"bold" if bold else "normal"),
                        bg=box["bg"],fg=color,**kwargs)
    head=tk.Frame(parent,bg=BG)
    head.pack(fill="x",pady=(0,10))
    title=scope[1] or ("账号总览" if scope[0] is None else scope[0] or "未分类")
    if star:
        completed, total_codes = page_counts(rows, coverage, scope)
        tk.Button(head,text=f"分页完成  {completed} / {total_codes}   ›",command=details,
                  bg="white",fg=BLUE,font=(font,9),relief="flat",cursor="hand2").pack(side="right")
        if supplement:
            tk.Button(head,text="本地补录  ›",command=supplement, bg="white",fg=BLUE,
                      font=(font,9),relief="flat",cursor="hand2").pack(side="right",padx=8)
    txt(head,title,14,INK,True).pack(side="left")
    if any(r.get("local") for r in rows):
        txt(head,"   含本地补录",9,"#975914").pack(side="left")
    if len(rows)>total:
        txt(head,f"   {len(rows)-total} 行待核，未计入统计",9,"#a04d38").pack(side="left")
    cards=tk.Frame(parent,bg=BG)
    cards.pack(fill="x")
    batches=len({(r["raw"]["pool_id"],r["raw"]["record_id"]) for r in valid}) if star else None
    average=(f"{sum(distances)/len(distances):.1f}".removesuffix(".0") if distances else "—")
    metrics=[("可统计抽数" if len(rows)>total else "观测总数",total,f"{batches} 批" if star else "按已录入记录"),
             ("五星",counts[5],f"角色 {sum(e.row['kind']=='角色' for e in events)}  ·  灵子 {sum(e.row['kind']=='灵子' for e in events)}"),
             ("五星占比",f"{counts[5]/total:.2%}" if total else "—",f"四星 {counts[4]}  ·  三星 {counts[3]}"),
             ("平均出金抽数",average,f"{len(distances)} 段"+(" · 含窗口首金" if first else " · 仅相邻五星"))]
    for i,(name,value,caption) in enumerate(metrics):
        cards.columnconfigure(i,weight=1,uniform="metric")
        cell=tk.Frame(cards,bg="white",padx=15,pady=8)
        cell.grid(row=0,column=i,sticky="nsew",padx=(0,10 if i<3 else 0))
        txt(cell,name,10,MUTED).pack(anchor="w")
        txt(cell,value,19,"#ad721b" if i==1 else BLUE,True).pack(anchor="w")
        txt(cell,caption,9,MUTED).pack(anchor="w")
    lower=tk.Frame(parent,bg=BG)
    lower.pack(fill="both",expand=True,pady=(12,0))
    lower.columnconfigure(0,weight=44,uniform="p")
    lower.columnconfigure(1,weight=56,uniform="p")
    lower.rowconfigure(0,weight=1)
    left=tk.Frame(lower,bg="white",padx=16,pady=10)
    left.grid(row=0,column=0,sticky="nsew",padx=(0,6))
    right=tk.Frame(lower,bg="white",padx=16,pady=10)
    right.grid(row=0,column=1,sticky="nsew",padx=(6,0))
    txt(left,"分池统计",12,INK,True).pack(anchor="w")
    txt(left,"全账号占比  ·  点击切换类别，范围可选活动池",9,MUTED).pack(anchor="w")
    categories=list(CATEGORY_NAMES.values())
    denominator=sum(not r.get("reason") for r in account)
    for category in dict.fromkeys(r["category"] for r in account):
        if category not in categories: categories.append(category)
    for i,cat in enumerate(categories[:6]):
        subset=[r for r in account if r["category"]==cat]
        good=[r for r in subset if not r.get("reason")]
        value=len(good)
        code=next((str(c) for c,v in CATEGORY_NAMES.items() if v==cat),"")
        if value:
            amount=f"{value} 抽    {sum(r['rarity']==5 for r in good)} 金"
        elif subset:
            amount="待核"
        else:
            amount=starview.empty_status(coverage, rows[0]["uid"], code)
        after=trailing(subset,coverage)
        if after is not None:
            amount+=f"   已垫 {after}"
        line=tk.Frame(left,bg="white")
        line.pack(fill="x",expand=True)
        name=cat or "未分类"
        widgets=[txt(line,name,10,BLUE if cat==scope[0] else INK,True),txt(line,amount,10,MUTED)]
        widgets[0].pack(side="left")
        widgets[1].pack(side="right")
        track=tk.Frame(line,bg=BG,height=7)
        track.pack(side="left",fill="x",expand=True,padx=10)
        bar=tk.Frame(track,bg=ACCENTS[i%5])
        bar.place(relwidth=value/max(1,denominator),relheight=1)
        if subset:
            for widget in widgets+[track,bar,line]:
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>",lambda e,k=name:jump(k))
    txt(right,"出金轨迹",12,INK,True).pack(anchor="w")
    tip="限定同类跨期计数，首金从查询起点算" if star else "仅统计同池相邻五星"
    txt(right,tip+"  ·  双击查看",9,MUTED).pack(anchor="w")
    if not events:
        txt(right,"此范围暂无已核对的五星",11,MUTED).pack(expand=True)
        return
    tree=ttk.Treeview(right,columns=("date","item","pool","count"),show="tree headings",height=1)
    tree.column("#0",width=46,minwidth=46,stretch=False)
    tree.heading("#0",text="")
    for col,name,width in zip(tree["columns"],("日期","五星","卡池","抽数"),(58,92,112,84)):
        tree.heading(col,text=name)
        tree.column(col,width=width,anchor="center")
    tree.tag_configure("alt",background="#f4f9fc")
    scroll=ttk.Scrollbar(right,command=tree.yview)
    scroll.pack(side="right",fill="y")
    tree.config(yscrollcommand=scroll.set)
    tree.pack(fill="both",expand=True,pady=(6,0))
    def inspect(event):
        iid=tree.identify_row(event.y)
        if iid:
            row=events[int(iid)].row
            portraits.inspect_item(parent,[e for e in events if (e.row["name"],e.row["kind"])==(row["name"],row["kind"])],font)
    tree.bind("<Double-1>",inspect)
    for i,event in enumerate(events):
        r=event.row
        icon=portraits.picture(tree,r,26,26)
        tree.insert("","end",iid=str(i),image=icon or "",values=(r["time"][5:10],r["name"],r["pool"],event.label),
                    tags=("alt",) if i%2==0 else ())
