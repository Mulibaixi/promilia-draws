"""Local, optional portraits. Asset paths are derived only from the bundled catalog."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from collections import defaultdict
from starview import ITEMS

ROOT = Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
ART = ROOT/"portraits"
if not getattr(sys,"frozen",False) and not ART.is_dir():
    ART = ROOT/"dist"/"portraits"
KEYS={(kind,name):key for key,(kind,name,stars) in ITEMS.items() if stars==5}


def picture(master,row,width,height):
    key=KEYS.get((row["kind"],row["name"]))
    if not key:
        return None
    root=master.winfo_toplevel()
    if not hasattr(root,"art_cache"):
        root.art_cache={}
    cache=root.art_cache
    ident=key,width,height
    if ident in cache:
        return cache[ident]
    for path in (ART/(key+".png"), ART/(key+".webp"), Path(__file__).with_name("portraits")/(key+".png")):
        if not path.is_file():
            continue
        try:
            from PIL import Image, ImageTk
            with Image.open(path,formats=("PNG","WEBP")) as source:
                if source.width*source.height>16000000:
                    continue
                source.thumbnail((width,height),Image.Resampling.LANCZOS)
                image=ImageTk.PhotoImage(source,master=master)
                cache[ident]=image
                return image
        except ImportError:
            return None
        except (OSError,ValueError,Image.DecompressionBombError,tk.TclError,KeyError):
            continue
    return None


def inspect_item(parent,events,font):
    row=events[0][0]
    win=tk.Toplevel(parent,bg="#eff6fb")
    win.title(row["name"]+"  ·  获得记录")
    win.transient(parent.winfo_toplevel())
    photo=picture(win,row,min(760,win.winfo_screenwidth()-130),min(370,win.winfo_screenheight()//2))
    if photo:
        tk.Label(win,image=photo,bg="#e4f1fc").pack(fill="x")
    tk.Label(win,text=f"★★★★★    {row['name']}   ·   {row['kind'] or '类型未知'}    ×{len(events)}",
             font=(font,13,"bold"),wraplength=440,fg="#955d15",bg=win["bg"]).pack(pady=12)
    box=tk.Frame(win,bg="white")
    box.pack(fill="both",expand=True,padx=14,pady=(0,14))
    table=ttk.Treeview(box,columns=("time","pool","distance"),show="headings",height=min(4,len(events)))
    for k,n,w in zip(table["columns"],("获得时间","卡池名称","出金抽数"),(210,155,100)):
        table.column(k,width=w,anchor="center")
        table.heading(k,text=n)
    for r,d,start in events:
        table.insert("","end",values=(r["time"],r["pool"],("首金 " if start else "")+str(d) if d else "—"))
    scroll=ttk.Scrollbar(box,command=table.yview)
    scroll.pack(side="right",fill="y")
    table.config(yscrollcommand=scroll.set)
    table.pack(fill="both",expand=True)


def gallery(parent,events,font):
    groups=defaultdict(list)
    for r,n,start in events:
        groups[r["kind"],r["name"]].append((r,n,start))
    tk.Label(parent,text=f"五星图鉴    {len(groups)} 种  ·  {len(events)} 次     点击查看大图和获得记录",
             font=(font,11,"bold"),bg=parent["bg"],fg="#264a67").pack(anchor="w",pady=(0,8))
    if not groups:
        tk.Label(parent,text="此范围暂无已核对的五星",bg="white",fg="#57728c",font=(font,12)).pack(fill="both",expand=True)
        return
    canvas=tk.Canvas(parent,bg=parent["bg"],highlightthickness=0)
    scroll=ttk.Scrollbar(parent,command=canvas.yview)
    scroll.pack(side="right",fill="y")
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(fill="both",expand=True)
    grid=tk.Frame(canvas,bg=parent["bg"])
    window=canvas.create_window(0,0,window=grid,anchor="nw")
    def wheel(e):
        if grid.winfo_reqheight()>canvas.winfo_height():
            canvas.yview_scroll(-1 if e.delta>0 else 1,"units")
    canvas.bind("<MouseWheel>",wheel)
    canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
    grid.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
    for c in range(4):
        grid.columnconfigure(c,weight=1,uniform="card")
    for i,((kind,name),items) in enumerate(groups.items()):
        row=items[0][0]
        card=tk.Frame(grid,bg="white",cursor="hand2")
        card.grid(row=i//4,column=i%4,sticky="nsew",padx=5,pady=(0,12))
        area=tk.Canvas(card,height=106,width=1,bg="#fdf3d9" if kind=="角色" else "#e3f0ff",highlightthickness=0)
        area.pack(fill="x")
        photo=picture(area,row,186,106)
        if photo:
            area.create_image(0,53,image=photo,tags="icon")
        else:
            area.create_text(0,53,text="✦  "+name[:1],fill="#a57939",font=(font,23,"bold"),tags="icon")
        area.bind("<Configure>",lambda e:e.widget.coords("icon",e.width/2,53))
        tk.Label(card,text=f"{name if len(name)<=8 else name[:7]+'…'}    ×{len(items)}",font=(font,11,"bold"),bg="white",fg="#253f57").pack(pady=(6,1))
        tk.Label(card,text=f"{kind or '未分类'}   ·   {row['time'][:10]}",font=(font,9),bg="white",fg="#536e88").pack(pady=(0,7))
        for widget in (card,*card.winfo_children()):
            widget.bind("<Button-1>",lambda e,items=items:inspect_item(parent,items,font))
            widget.bind("<MouseWheel>",wheel)
