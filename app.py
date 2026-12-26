import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ThreadPoolExecutor
import core
import updater
from update_ui import Updates
import dashboard
import distribution
import monthly
import notes_ui
import portraits
import game_window
from labels import CATEGORY_NAMES
import starview
import ocr
import game_log
from watch import Watcher

ASSETS = Path(__file__).resolve().parent
from stats import summarize, scopes, filtered, detail_matches

DB = Path.home() / ".promilia-draws" / "history.sqlite3"
BG, INK, BLUE, MUTED = "#eff6fb", "#203c56", "#2876ac", "#516f88"
FONT = "Microsoft YaHei UI" if os.name == "nt" else "TkDefaultFont"


def label(parent, text, size=10, color=INK, bold=False):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                    font=(FONT, size, "bold" if bold else "normal"))


def button(parent, title, action, primary=False):
    tk.Button(parent, text=title, command=action, font=(FONT, 10),
              bg=BLUE if primary else "white", fg="white" if primary else BLUE,
              relief="flat", padx=13, pady=6, cursor="hand2").pack(side="right", padx=4)


class AccountBox(ttk.Combobox):
    """Selection by index keeps equal masked suffixes isolated."""
    def __init__(self,parent):
        super().__init__(parent,state="readonly",width=16,font=(FONT,10))
        self.accounts=[]

    def choices(self,accounts):
        previous=self.get()
        self.accounts=accounts
        names=[]
        for i,uid in enumerate(accounts,1):
            if uid.startswith(starview.PREFIX):
                value=uid.removeprefix(starview.PREFIX)
                uid="星图 · ••••"+(value[-4:] if len(value)>4 else "")
            names.append(f"{i}  {uid}")
        self["values"]=names
        self.set(previous if previous in accounts else (accounts[0] if accounts else ""))

    def get(self):
        index=self.current()
        return self.accounts[index] if index>=0 else super().get()

    def set(self,value):
        if value in self.accounts:
            self.current(self.accounts.index(value))
        else:
            super().set(value)


class App:
    def __init__(self, root):
        self.root = root
        if float(root.tk.call("tk","scaling"))>1.5:
            root.tk.call("tk","scaling",1.5)
        root.title(f"星屿 · 蓝原观测手记   {updater.VERSION}")
        root.geometry(f"1086x{max(680,min(790,root.winfo_screenheight()-88))}")
        root.minsize(900, 650)
        root.configure(bg=BG)
        self.view = "概览"
        self.detail_scope = None
        self.month = None
        self.relative_distribution = tk.BooleanVar(root)
        self.watcher = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.task = None
        self.icon = tk.PhotoImage(file=str(ASSETS/"compass.png"))
        root.iconphoto(True,self.icon)
        if os.name == "nt":
            root.iconbitmap(str(ASSETS/"compass.ico"))
        banner = tk.Canvas(root, bg="#f5fbff", height=116, highlightthickness=0)
        banner.pack(fill="x")
        if updater.ART:
            self.sky = tk.PhotoImage(file=str(ASSETS/"sky.png")).subsample(2)
            scene = banner.create_image(0,-32,image=self.sky,anchor="nw")
            banner.bind("<Configure>",lambda e: banner.coords(scene,max(-125,e.width-self.sky.width()),-32))
        eyebrow=banner.create_text(34,24,text="P R O M I L I A    /    观 测 档 案",font=(FONT,9,"bold"),fill=BLUE,anchor="w")
        heading=banner.create_text(31,60,text="星屿  ·  观测手记",font=(FONT,24,"bold"),fill=INK,anchor="w")
        banner.create_text(34,99,text="蓝色星原：旅谣     /     非官方工具     ·     本地保存",font=(FONT,10),fill=MUTED,anchor="w")
        def fit_height(event):
            if event.widget is root:
                banner.config(height=66 if event.height<715 else 116)
                banner.coords(heading,31,33 if event.height<715 else 60)
                banner.itemconfigure(eyebrow,state="hidden" if event.height<715 else "normal")
        root.bind("<Configure>",fit_height)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview",font=(FONT,10),rowheight=31,foreground=INK,
                        background="white",fieldbackground="white",borderwidth=0)
        style.configure("Treeview.Heading",font=(FONT,10,"bold"),background="#dceffa",
                        foreground=INK,padding=5,relief="flat")
        style.configure("TCombobox",padding=5,arrowsize=14)
        style.map("TCombobox",fieldbackground=[("readonly","white")])
        root.protocol("WM_DELETE_WINDOW",self.close)
        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=20, pady=15)
        self.uid = AccountBox(bar)
        self.pool = ttk.Combobox(bar,state="readonly",width=21,font=(FONT,10))
        for name, box in zip(("账号", "范围"), (self.uid,self.pool)):
            label(bar,name,color=MUTED).pack(side="left",padx=5)
            box.pack(side="left")
        self.uid.bind("<<ComboboxSelected>>", self.pools)
        self.pool.bind("<<ComboboxSelected>>", self.draw)
        self.auto = tk.Menubutton(bar,text="自动获取  ▾",font=(FONT,10,"bold"),
                                  bg=BLUE,fg="white",padx=13,pady=6,relief="flat",cursor="hand2")
        menu = tk.Menu(self.auto,tearoff=0,font=(FONT,10))
        self.auto.config(menu=menu)
        menu.add_command(label="监测星图 data.json / 本地 JSON…",command=self.watch)
        menu.add_command(label="停止监测",command=self.stop)
        if os.name == "nt":
            menu.add_separator()
            menu.add_command(label="读取游戏历史窗口（实验）…",command=self.read_window)
            menu.add_command(label="识别观测截图…",command=self.screenshot)
            menu.add_command(label="查找游戏日志中的观测时间…",command=self.logs)
        self.auto.pack(side="right",padx=4)
        button(bar,"导入 JSON",self.load)
        button(bar,"手动录入",self.manual)
        export = tk.Menubutton(bar,text="导出备份  ▾",font=(FONT,10,"bold"),
                               bg=BLUE,fg="white",padx=13,pady=6,relief="flat",cursor="hand2")
        menu = tk.Menu(export,tearoff=0,font=(FONT,10))
        export.config(menu=menu)
        menu.add_command(label="导出当前范围（JSON / CSV）…",command=self.save)
        menu.add_command(label="导出各月汇总（无账号 CSV）…",command=self.save_months)
        menu.add_command(label="备份全部账号（SQLite）…",command=self.backup)
        export.pack(side="right",padx=4)
        def fit_toolbar(event):
            compact=event.width<985
            self.uid.config(width=13 if compact else 16)
            self.pool.config(width=17 if compact else 21)
            for widget in bar.winfo_children():
                if isinstance(widget,(tk.Button,tk.Menubutton)):
                    widget.config(padx=7 if compact else 13)
        bar.bind("<Configure>",fit_toolbar)
        nav = tk.Frame(root,bg=BG)
        nav.pack(fill="x",padx=24,pady=(0,10))
        self.nav={}
        for title in ("概览","五星图鉴","出金分布","月度回顾","观测明细"):
            tab=tk.Button(nav,text=title,font=(FONT,10,"bold"),relief="flat",
                          cursor="hand2",padx=13,pady=5,command=lambda name=title:self.switch(name))
            tab.pack(side="left")
            self.nav[title]=tab
        self.caption=label(nav,"",9,MUTED)
        self.caption.pack(side="right")
        self.status = label(root,"只读导入所选文件  ·  按账号、观测类别、卡池名称和记录 ID 去重",9,MUTED)
        self.status.pack(side="bottom",pady=10)
        self.body = tk.Frame(root,bg=BG)
        self.body.pack(fill="both",expand=True,padx=24)
        DB.parent.mkdir(exist_ok=True)
        self.refresh()
        self.updates = Updates(self,banner,DB.parent)

    def close(self):
        if not self.updates.closing():
            return
        self.stop(refresh=False)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.root.destroy()

    def stop(self, refresh=True):
        if self.watcher:
            self.root.after_cancel(self.watch_timer)
            self.watcher.stop()
            self.watcher = None
            self.auto.config(text="自动获取  ▾")
            self.status.config(text="已停止监测，已开始的写入仍可能完成。")
            if refresh:
                self.root.after(500,self.refresh)

    def watch(self):
        path = filedialog.askopenfilename(title="选择要监测的本地记录",filetypes=[("JSON","*.json")])
        if path and messagebox.askokcancel("开启自动获取",
                f"仅在本次运行中，每秒检查此文件，稳定后自动合并到本机数据库。\n{path}\n\n仅选择可信的抽卡记录。不会修改源文件，停止监测不会撤销导入。"):
            watcher = Watcher(DB,path)
            self.stop()
            self.watcher = watcher
            self.watch_timer = self.root.after(1000,self.tick)
            self.auto.config(text="监测中  ▾")
            self.status.config(text="正在监测  ·  "+Path(path).name[:70])

    def tick(self):
        try:
            if self.watcher:
                result = self.watcher.poll()
                if result is not None:
                    self.imported(result)
        except ValueError as error:
            self.status.config(text="监测异常  ·  "+str(error)[:85])
        finally:
            if self.watcher:
                self.watch_timer = self.root.after(1000,self.tick)

    def process(self,func,path,callback,on_error=None):
        if self.task:
            messagebox.showinfo("请稍候","上一项识别尚未完成。")
            return
        self.status.config(text="正在本机识别…")
        self.task = self.worker.submit(func,path)
        def check():
            if not self.task.done():
                self.root.after(100,check)
                return
            task,self.task = self.task,None
            self.status.config(text="识别结束  ·  未自动写入数据库")
            try:
                result=task.result()
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(exc)
                return
            callback(result)
        self.root.after(100,check)

    def read_window(self):
        if not messagebox.askokcancel("从游戏窗口读取观测历史",
                "请打开游戏内同一账号、同一活动池的历史首页，保持窗口可见。\n\n"
                "每次确认仅请求 AzurPromilia.exe 的游戏窗口绘制一次客户区。"
                "整个游戏客户区在内存中交给 Windows OCR，请确认只显示历史页。"
                "不抓取桌面、不操作游戏、不访问游戏内存或登录凭据。\n\n"
                "需要你手动翻页。若游戏不支持窗口读取，请改用导入截图。现在读取第一页吗？"):
            return
        pages=[]
        def finish():
            if pages:
                self.manual([r for page in pages for r in page])
        def fail(error):
            messagebox.showwarning("未追加本页",str(error)+("。可继续核对之前的页面。" if pages else ""))
            finish()
        def received(rows):
            try:
                game_window.append_page(pages,rows)
            except ValueError as exc:
                fail(exc)
                return
            answer=messagebox.askyesnocancel("已读取观测记录",
                f"已读 {len(pages)} 页，共 {sum(map(len,pages))} 行。最近一页识别出 {len(rows)} 行。\n\n"
                "是：先在游戏中翻到下一页，再点此处读取。\n否：结束读取并校对。\n取消：丢弃本次草稿。")
            if answer:
                read()
            elif answer is False:
                finish()
        def read():
            self.process(lambda _:game_window.capture(),None,received,fail)
        read()

    def screenshot(self):
        path = filedialog.askopenfilenames(title="选择同账号同池截图（多页请按页码命名，含表头）",
                                           filetypes=[("截图","*.png *.jpg *.jpeg *.bmp")])
        if path:
            if len(path)>1 and not messagebox.askokcancel("合并截图",
                    f"共 {len(path)} 页。请确认同一账号、类别和活动池，且页面不重叠。按文件名中的页码排序，第一页最新。同分钟顺序请在保存前核对。"):
                return
            self.process(ocr.recognize_pages,path,self.manual)

    def logs(self):
        if not messagebox.askokcancel("只读查找观测时间",
                "请选择游戏内 PersistentDataPath 下的 Log 文件夹。只读其中符合命名的 MJLog 日志，查找观测响应的时间。日志可能包含个人信息，程序不会上传或保存原文。\n\n无法确定账号、星级、物品或抽数。结果仅供核对，不会计入统计。"):
            return
        folder = filedialog.askdirectory(title="选择 PersistentDataPath / Log",mustexist=True)
        if folder:
            self.process(game_log.candidates,folder,self.times)

    def times(self,values):
        if not values:
            messagebox.showinfo("观测时间","没有找到可确认的时间线索。")
            return
        win = tk.Toplevel(self.root,bg=BG)
        win.title("观测时间线索")
        label(win,"可能的观测时间  ·  本机时间，仅供核对",12,INK,True).pack(padx=20,pady=12)
        label(win,"时间可能涉及不同账号和卡池，同秒合并，不计入统计。",10,MUTED).pack(padx=20)
        box = tk.Listbox(win,height=12,font=(FONT,11),relief="flat")
        box.pack(fill="both",expand=True,padx=20,pady=12)
        box.insert("end",*reversed(values))
        def use():
            if box.curselection():
                value = box.get(box.curselection()[0])
                win.destroy()
                self.manual("? "+value+" ? ? ?")
        button(win,"用所选时间录入",use,True)

    def refresh(self, selected_uid=None):
        # A local banner rename changes the display label but not its source identity.
        previous = getattr(self, "rows", [])
        banner = None
        if previous and "raw" in previous[0] and self.scopes.get(self.pool.get(), (None, None))[1] is not None:
            banner = previous[0]["raw"]["pool_id"]
        self.all, self.coverage = core.snapshot(DB)
        self.uid.choices(sorted({r["uid"] for r in self.all} | {k[0] for k in self.coverage}))
        if selected_uid is not None:
            self.uid.set(selected_uid)
        elif banner is not None and previous[0]["uid"] == self.uid.get():
            row = next((r for r in self.all if r["uid"] == previous[0]["uid"] and r["raw"]["pool_id"] == banner), None)
            if row:
                self.pool.set(row["category"]+"  /  "+row["pool"])
        self.pools()

    def select(self, box, values):
        box["values"] = values
        if box.get() not in values:
            box.set(values[0] if values else "")

    def pools(self, *_):
        account = [r for r in self.all if r["uid"]==self.uid.get()]
        self.scopes = scopes(account,core.CATEGORIES)
        if _:
            self.pool.set("账号总览")
        self.select(self.pool,list(self.scopes))
        self.draw()

    def switch(self, name):
        self.view=name
        self.draw()

    def jump(self, key):
        self.pool.set(key)
        self.draw()

    def show_date(self, date):
        self.detail_filters = ("日期 " + date, False, 0)
        self.switch("观测明细")

    def draw(self, *_):
        for key,tab in self.nav.items():
            tab.config(bg=BLUE if self.view==key else "white",fg="white" if self.view==key else MUTED)
        self.caption.config(text="")
        for widget in self.body.winfo_children():
            widget.destroy()
        scope = self.scopes[self.pool.get()]
        if self.detail_scope != (self.uid.get(),scope):
            self.month = None
        if self.view != "观测明细" or self.detail_scope != (self.uid.get(),scope):
            self.detail_filters = ("", False, 0)
        self.detail_scope = self.uid.get(),scope
        self.rows = filtered(self.all,self.uid.get(),scope)
        if self.rows:
            self.root.title(f"星屿 · 蓝原观测手记   {updater.VERSION}     |     {self.pool.get()}")
        if not self.rows:
            box = tk.Frame(self.body,bg="white")
            box.pack(fill="both",expand=True)
            if self.uid.get().startswith(starview.PREFIX):
                self.root.title(f"星屿 · 蓝原观测手记   {updater.VERSION}  |  星图")
                label(box,"本账号没有已导入的星图奖励行",15,INK,True).pack(pady=25)
                for (uid,code),obs in list(self.coverage.items()):
                    if uid==self.uid.get():
                        label(box,f"{CATEGORY_NAMES.get(int(code),'未收录类别')}  ·  {obs['pages']} 页  ·  "+("分页完成" if obs["complete"] else "分页未完成")).pack()
                return
            label(box,"✦",34,"#e4af52").pack(pady=(60,10))
            label(box,"记录第一次观测",18,INK,True).pack()
            label(box,"选择「导入 JSON」读取星图 data.json，或用「自动获取」监测文件更新。",11,MUTED).pack(pady=14)
            label(box,'[{"uid":"1001", "category":"弦定观测", "pool":"示例活动", "kind":"灵子", "id":"1", "name":"示例",\n "rarity":5, "time":"2026-12-01 12:00:00"}]',10,BLUE).pack()
            label(box,"上方为自定义格式。无需登录，Windows 也支持本机截图识别。",10,MUTED).pack(pady=20)
            return
        star="raw" in self.rows[0]
        dates=[r["time"][:10] for r in self.rows if r["time"]]
        if dates:
            self.caption.config(text=f"{min(dates)}   —   {max(dates)}    ·    "+("北京时间" if star else "记录时间"))
        account=[r for r in self.all if r["uid"]==self.uid.get()]
        supplement = None
        if star and self.view in ("概览","观测明细") and starview.supplements(account):
            supplement = lambda: notes_ui.show(self.root, DB, account, FONT, self.refresh)
        if self.view=="月度回顾":
            monthly.render(self.body, self.rows, FONT, self.month,
                           lambda month: setattr(self, "month", month), self.show_date)
            return
        if self.view=="出金分布":
            distribution.render(self.body,account,self.coverage,scope,FONT,self.relative_distribution)
            return
        if self.view=="五星图鉴":
            events=dashboard.scoped_history(account,self.coverage,scope)
            portraits.gallery(self.body,events,FONT)
            return
        if self.view=="概览":
            dashboard.overview(self.body,self.rows,account,self.coverage,FONT,self.jump,self.star_details,scope,supplement)
            return
        tools = tk.Frame(self.body,bg=BG)
        tools.pack(fill="x",pady=(0,6))
        label(tools,"观测明细",11,INK,True).pack(side="left")
        label(tools,"   名称 / ID / 卡池 / 日期 ",9,MUTED).pack(side="left")
        query = tk.StringVar(value=self.detail_filters[0])
        search = ttk.Entry(tools,textvariable=query,width=18)
        search.pack(side="left")
        gold = tk.BooleanVar(value=self.detail_filters[1])
        toggle = tk.Checkbutton(tools,variable=gold,text="仅五星",bg=BG,fg=INK,
                       activebackground=BG,font=(FONT,10))
        toggle.pack(side="left",padx=6)
        info = label(tools,"",9,MUTED)
        detail = tk.Frame(self.body,bg=BG)
        detail.pack(side="bottom",fill="x",pady=(6,0))
        if supplement:
            button(detail, "本地补录  ›", supplement)
        label(detail,"选中行的记录 ID  ",9,MUTED).pack(side="left")
        identity = tk.StringVar()
        ttk.Entry(detail,textvariable=identity,state="readonly",font=(FONT,10)).pack(side="left",fill="x",expand=True)
        reward = label(detail,"",9,MUTED)
        reward.pack(side="right")
        visible = []
        def identify(*_):
            selected = tree.selection()
            row = visible[tree.index(selected[0])] if selected else None
            raw = row.get("raw") if row else None
            identity.set(raw["record_id"] if raw else row["id"] if row else "")
            local = "   本地补录 "+row["local"] if raw and row["local"] else ""
            reward.config(text=f"  奖励序号 {raw['reward_index']}"+local if raw else "")
        page = 0
        def show(target):
            nonlocal page
            needle = query.get().strip().casefold()
            hits = detail_matches(self.rows, needle, gold.get())
            pages = max(1,(len(hits)+99)//100)
            page = min(max(0,target),pages-1)
            self.detail_filters = query.get(), gold.get(), page
            info.config(text=f"{len(hits)} 条   ·   {page+1} / {pages}")
            tree.delete(*tree.get_children())
            visible[:] = hits[page*100:page*100+100]
            identify()
            for i,r in enumerate(visible):
                tag = "gold" if r["rarity"]==5 else ("stripe" if i%2 else "plain")
                values = [r[k] or "—" for k in cols]
                if r.get("reason"):
                    values[1] = r["reason"]+" · "+r["name"]
                    tag = "pending"
                tree.insert("", "end", values=values,tags=(tag,))
            tree.yview_moveto(0)
        button(tools,"下一页",lambda:show(page+1))
        info.pack(side="right",padx=6)
        button(tools,"上一页",lambda:show(page-1))
        query.trace_add("write",lambda *_:show(0))
        toggle.config(command=lambda:show(0))
        cols = ("kind","name","rarity","category","pool","time")
        tree = ttk.Treeview(self.body,columns=cols,show="headings")
        for key,title,width in zip(cols,("类型","名称","星级","观测类别","卡池名称","抽卡时间"),(70,150,55,105,125,175)):
            tree.heading(key,text=title)
            tree.column(key,width=width,anchor="center")
        tree.bind("<<TreeviewSelect>>",identify)
        tree.tag_configure("pending",foreground="#a25342",background="#fff2ed")
        tree.tag_configure("gold",foreground="#986114",background="#fff7e6")
        scroll = ttk.Scrollbar(self.body,command=tree.yview)
        scroll.pack(side="right",fill="y")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill="both",expand=True)
        tree.tag_configure("stripe",background="#f5fafe")
        show(self.detail_filters[2])

    def imported(self, result, selected_uid=None):
        added, skipped = result
        self.refresh(selected_uid)
        self.status.config(text=f"新增 {added} 行    ·    已有 {skipped} 行    ·    导出文件包含完整账号")

    def star_details(self):
        uid = self.uid.get()
        account = [r for r in self.all if r["uid"]==uid]
        codes = {c:"" for u,c in self.coverage if u==uid}
        codes.update({r["code"]:r["category"] for r in account})
        win = tk.Toplevel(self.root,bg=BG)
        win.title("星图分类与分页")
        win.transient(self.root)
        win.grab_set()
        label(win,"观测记录  ·  最近分页状态",13,INK,True).pack(padx=20,pady=12)
        label(win,"分页完成代表本次查询已读至末页，无法证明更早的历史完整。",9,MUTED).pack(padx=18)
        for code in sorted(codes,key=int):
            obs=self.coverage.get((uid,code))
            title=CATEGORY_NAMES.get(int(code),codes[code] or "未收录类别 "+code)
            detail="未观测"
            if obs:
                when=starview.clock(obs["observedAt"]) or "时间未知"
                detail=f"{obs['pages']} 页   ·   "+("完成" if obs["complete"] else "未完成")+"   ·   "+when
            label(win,title+"      "+detail,10,INK).pack(anchor="w",padx=24,pady=8)
        unknown=[c for c in codes if int(c) not in CATEGORY_NAMES]
        if unknown:
            selector=ttk.Combobox(win,state="readonly",values=unknown)
            selector.current(0)
            selector.pack()
            chosen=ttk.Combobox(win,state="readonly",values=("取消关联",*core.CATEGORIES))
            chosen.current(0)
            chosen.pack()
            def submit():
                core.set_label(DB,uid.removeprefix(starview.PREFIX),selector.get(),
                               chosen.get() if chosen.current()>0 else "")
                win.destroy()
                self.pool.set("账号总览")
                self.refresh()
            button(win,"关联未知类别",submit,True)
        button(win,"关闭",win.destroy)

    def load(self):
        path = filedialog.askopenfilename(title="只读导入自己的记录（星图 data.json、标准数组或 schema 2）",filetypes=[("JSON","*.json")])
        if path:
            previous=set(self.uid.accounts)
            self.imported(core.import_file(DB,path))
            added=set(self.uid.accounts)-previous
            if len(added)==1:
                self.uid.set(added.pop())
                self.pools(True)

    def manual(self, draft=""):
        win = tk.Toplevel(self.root,bg=BG)
        win.title("批量录入观测")
        win.transient(self.root)
        win.grab_set()
        table = isinstance(draft,list)
        initial = ""
        if table:
            banners = {r["pool"] for r in draft}
            if len(banners)==1:
                initial = next(iter(banners))
            draft = "\n".join(f"? {r['time']} {r['rarity']} {r['kind']} {r['name']}" +
                                ("" if initial else " | "+r["pool"]) for r in reversed(draft))
        label(win,"账号或代号").pack(anchor="w",padx=18,pady=4)
        uid = ttk.Combobox(win,values=sorted({r["uid"] for r in self.all if "raw" not in r}),width=58)
        uid.pack(fill="x",padx=18)
        label(win,"观测类别  ·  对照历史页左侧选中的标签").pack(anchor="w",padx=18,pady=4)
        category = ttk.Combobox(win,values=core.CATEGORIES,state="readonly")
        category.pack(fill="x",padx=18)
        label(win,"本批卡池  ·  请按具体活动区分，同类型不同期也要分开").pack(anchor="w",padx=18,pady=4)
        pool = ttk.Combobox(win,width=58)
        pool.pack(fill="x",padx=18)

        def choices(*_):
            if not table:
                pool.set("")
            pool["values"] = sorted({r["pool"] for r in self.all if r["uid"]==uid.get().strip() and r["category"]==category.get()})
        category.bind("<<ComboboxSelected>>",choices)
        uid.bind("<<ComboboxSelected>>",choices)
        uid.bind("<KeyRelease>",choices)
        if not draft and not self.uid.get().startswith(starview.PREFIX):
            uid.set(self.uid.get())
        choices()
        if table:
            pool.set(initial)
            label(win,"已翻转为旧 → 新，秒缺失补 00。同分钟跨页请合并后补号。",10,BLUE).pack()
            if not initial:
                label(win,"存在不同池名。仅保留同一池的行，核对后去掉行末 | 池名。",10,"#975914").pack()
        label(win,"每行填写  记录ID 日期 时间 星级 类型 名称  ·  用空格分隔",10).pack(pady=(10,0))
        label(win,"1 2026-12-01 12:00:00 5 角色 示例角色",10,BLUE).pack()
        label(win,"无原始 ID 时请按先后连续编号，重复录入须沿用相同编号。",9,MUTED).pack(padx=18)
        area = tk.Text(win,width=58,height=8,font=(FONT,10))
        area.pack(padx=18,pady=12)

        if draft:
            area.insert("1.0",draft)
            label(win,"请核对每行并补齐 ?，删除无关文字。未核对前请勿保存。",10,"#975914").pack()

        def number():
            if messagebox.askokcancel("按同秒顺序编号","请先按抽取先后排列同一秒的完整记录。仅替换开头的 ? 。重录须保持同一顺序，跨截图的同秒记录请合并后编号。",parent=win):
                text = ocr.number_rows(area.get("1.0","end-1c"))
                area.delete("1.0","end")
                area.insert("1.0",text)

        def submit():
            rows = []
            for i,line in enumerate(area.get("1.0","end").splitlines(),1):
                if not line.strip():
                    continue
                parts = line.split(maxsplit=5)
                if "?" in line or "|" in line or len(parts)!=6 or parts[4] not in core.KINDS or parts[3] not in ("1","2","3","4","5"):
                    raise ValueError(f"请检查第 {i} 行的格式、类型（角色或灵子）和星级")
                identity,date,time,stars,kind,name = parts
                rows.append(dict(uid=uid.get(),pool=pool.get(),id=identity,
                                 category=category.get(),kind=kind,
                                 time=date+" "+time,rarity=int(stars),name=name))
            if not rows or not uid.get().strip() or not category.get() or not pool.get().strip() or "?" in pool.get():
                raise ValueError("请填写账号、选择观测类别与本批卡池，并录入至少一条记录")
            if not messagebox.askokcancel("核对卡池",
                    f"账号  {uid.get().strip()}\n卡池  {category.get()} / {pool.get().strip()}\n共 {len(rows)} 条\n\n请确认所有记录均来自这一卡池。其他卡池请分批录入。", parent=win):
                return
            result = core.import_rows(DB,rows)
            self.pool.set(category.get()+"  /  "+rows[0]["pool"])
            win.destroy()
            self.imported(result, rows[0]["uid"])

        foot = tk.Frame(win,bg=BG)
        foot.pack(fill="x",padx=14,pady=(0,14))
        button(foot,"保存到本机",submit,True)
        if draft:
            button(foot,"补齐记录 ID",number)

    def backup(self):
        folder = filedialog.askdirectory(title="选择备份目录（包含全部账号，未加密）",mustexist=True)
        if folder:
            target = core.backup_database(DB,folder)
            messagebox.showinfo("全部账号已备份",f"备份文件已保存到\n{target}")

    def save_months(self):
        self.save(summary=True)

    def save(self, summary=False):
        if not self.rows:
            messagebox.showinfo("暂无记录","请先导入或手动录入观测。")
            return
        rows = self.rows
        if rows != filtered(self.all,self.uid.get(),self.scopes[self.pool.get()]):
            raise ValueError("卡池选择已变化，请重新选择后导出")
        if summary:
            path = filedialog.asksaveasfilename(title=f"当前范围全部月份，按类别汇总，不含账号与池名  /  {self.pool.get()}",
                initialfile="观测月报.csv",defaultextension=".csv",filetypes=[("CSV","*.csv")])
        else:
            path = filedialog.asksaveasfilename(title=f"导出将包含完整账号，请谨慎分享  /  {self.pool.get()}",
                defaultextension=".json",filetypes=[("JSON","*.json"),("CSV","*.csv")])
        if path:
            if self.watcher and Path(path).resolve()==self.watcher.path.resolve():
                raise ValueError("不能覆盖正在监测的源文件，请另选导出位置")
            if summary:
                monthly.export_summary(rows, path)
                self.status.config(text=f"已导出当前范围各月汇总，不含账号和池名  ·  {Path(path).name}")
            else:
                core.export_file(rows,path)
                self.status.config(text=f"已导出范围 {len(rows)} 条记录  ·  {Path(path).name}")


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    root = tk.Tk()
    def report(kind, error, traceback):
        messagebox.showerror("操作失败",str(error),parent=root.grab_current() or root)
    root.report_callback_exception = report
    try:
        app = App(root)
    except Exception as error:
        messagebox.showerror("启动失败",str(error))
        root.destroy()
    else:
        root.mainloop()
