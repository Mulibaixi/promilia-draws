import app, tempfile
from pathlib import Path
from unittest.mock import patch
with tempfile.TemporaryDirectory() as folder:
    app.DB = Path(folder)/"test.db"
    root = app.tk.Tk()
    root.withdraw()
    with patch.object(app.updater,"FROZEN",True):
        ui = app.App(root)
    menu = root.nametowidget(ui.updates.button.cget("menu"))
    assert menu.entrycget("end","label") == "取消本次更新"
    assert not ui.updates.auto.get()
    assert not ui.rows
    with patch.object(app.filedialog, "askopenfilename", return_value="example.json"):
        ui.load()
        ui.load()
    root.update()
    assert len(ui.rows)==6 and app.summarize(ui.rows)[1:]==([3],1)
    with patch.object(app.filedialog, "askdirectory", side_effect=["", folder]), \
         patch.object(app.messagebox, "showinfo") as info:
        ui.backup()
        info.assert_not_called()
        ui.backup()
        info.assert_called_once()
    backup, = Path(folder).glob("*.sqlite3")
    assert app.core.records(backup) == app.core.records(app.DB)
    ui.switch("出金分布")
    def distribution_controls():
        chart = next(w for w in ui.body.winfo_children() if isinstance(w,app.tk.Canvas))
        toggle = next(w for box in ui.body.winfo_children() for w in box.winfo_children()
                      if isinstance(w,app.tk.Checkbutton))
        root.update_idletasks()
        return chart, toggle

    def chart_labels(chart):
        return [chart.itemcget(i,"text") for i in chart.find_all() if chart.type(i)=="text"]

    chart, toggle = distribution_controls()
    toggle.invoke()
    assert "100.0%" in chart_labels(chart)
    ui.refresh()
    chart, toggle = distribution_controls()
    assert ui.relative_distribution.get()
    toggle.invoke()
    assert "1" in chart_labels(chart) and "100.0%" not in chart_labels(chart)

    def detail_controls():
        tree = next(w for w in ui.body.winfo_children() if isinstance(w,app.ttk.Treeview))
        search, identity = [w for frame in ui.body.winfo_children() for w in frame.winfo_children()
                            if isinstance(w,app.ttk.Entry)]
        return tree, search, identity

    ui.switch("观测明细")
    tree, search, identity = detail_controls()
    for keyword, count in [("示例池",6),("2026-01",6),("月影",3),("13",1)]:
        search.delete(0,"end")
        search.insert(0,keyword)
        assert len(tree.get_children())==count
    tree.selection_set(tree.get_children()[0])
    root.update()
    assert identity.get()=="13"
    search.insert("end","x")
    assert not identity.get() and not tree.get_children()
    search.delete(0,"end")
    search.insert(0,"示例池")
    next(w for w in search.master.winfo_children() if isinstance(w,app.tk.Checkbutton)).invoke()
    ui.refresh()
    tree, search, identity = detail_controls()
    assert search.get()=="示例池" and len(tree.get_children())==2
    ui.jump("未分类")
    tree, search, identity = detail_controls()
    assert not search.get() and len(tree.get_children())==6
    ui.jump("账号总览")
    ui.switch("概览")
    for ext in ("csv","json"):
        target = Path(folder)/("out."+ext)
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(target)):
            ui.save()
        assert target.stat().st_size
    assert app.core.import_file(app.DB,target)==(0,6)
    report = Path(folder)/"summary.csv"
    with patch.object(app.filedialog, "asksaveasfilename", return_value=str(report)):
        ui.save_months()
    assert report.read_text(encoding="utf-8-sig").splitlines()[1:] == ["2026-01,未分类,6,2,0"]
    ui.manual()
    win=root.grab_current()
    widgets=win.winfo_children()
    next(w for w in widgets if isinstance(w,app.tk.Text)).insert("1.0","14 2026-01-01 11:00:00 3 灵子 星")
    fields=[w for w in widgets if isinstance(w,app.ttk.Combobox)]
    assert not fields[1].get()
    fields[1].set("弦定观测")
    fields[2].set("活动甲")
    with patch.object(app.messagebox,"askokcancel",return_value=True):
        widgets[-1].winfo_children()[0].invoke()
    assert len(ui.rows)==1 and ui.rows[0]["category"]=="弦定观测"
    original = ui.pool.get()
    app.core.import_rows(app.DB,[dict(ui.rows[0],pool="another",rarity=5)])
    ui.refresh()
    assert len(ui.rows)==1 and ui.rows[0]["category"]=="弦定观测"
    ui.pool.set("弦定观测  /  another")
    ui.draw()
    assert len(ui.rows)==1 and ui.rows[0]["pool"]=="another"
    with patch.object(app.filedialog,"asksaveasfilename",return_value=str(target)):
        ui.save()
    import json
    assert json.loads(target.read_text(encoding="utf8"))==ui.rows
    ui.manual("? 2026-12-01 12:00:01 5 X")
    dialog=root.grab_current()
    assert all(not w.get() for w in dialog.winfo_children() if isinstance(w,app.ttk.Combobox))
    dialog.destroy()
    ui.pool.set("账号总览")
    ui.draw()
    assert len(ui.rows)==8
    ui.pool.set("弦定观测")
    ui.draw()
    assert len(ui.rows)==2
    import sys
    if len(sys.argv)>1:
        draft=app.ocr.recognize(sys.argv[1])
        assert len(draft)==5 and [r["rarity"] for r in draft]==[5,3,3,3,3]
        for attempt in range(2):
            ui.manual(draft)
            dialog=root.grab_current()
            children=dialog.winfo_children()
            user,cat,banner=[w for w in children if isinstance(w,app.ttk.Combobox)]
            assert not user.get() and not cat.get() and banner.get()==draft[0]["pool"]
            user.set("screenshot")
            cat.set("弦定观测")
            save,number=children[-1].winfo_children()
            with patch.object(app.messagebox,"askokcancel",return_value=True):
                number.invoke()
                save.invoke()
            assert len(ui.rows)==5 and len({r["id"] for r in ui.rows})==5
            assert ui.rows[-1]["kind"]=="角色" and ui.rows[-1]["rarity"]==5
    from test_starview import sample
    doc=sample()
    target.write_text(json.dumps(doc))
    with patch.object(app.filedialog,"askopenfilename",return_value=str(target)):
        ui.load()
    ui.uid.set("星图 · "+doc["account"]["uid"])
    ui.pools(None)
    assert len(ui.rows)==10
    ui.switch("观测明细")
    tree, search, identity = detail_controls()
    tree.selection_set(tree.get_children()[0])
    root.update()
    assert identity.get()==str(ui.rows[-1]["raw"]["record_id"])
    ui.switch("概览")
    def find_tree(parent):
        for widget in parent.winfo_children():
            if isinstance(widget, app.ttk.Treeview):
                return widget
            nested = find_tree(widget)
            if nested is not None:
                return nested
    ui.coverage[ui.uid.get(),"7"]["complete"] = False
    ui.draw()
    track = find_tree(ui.body)
    assert track.set(track.get_children()[0],"count") == "分页未完成"
    ui.switch("五星图鉴")
    events = app.dashboard.scoped_history(ui.rows, ui.coverage, (None,None))
    app.portraits.inspect_item(ui.body, events, app.FONT)
    popup = next(w for w in ui.body.winfo_children() if isinstance(w,app.tk.Toplevel))
    listing = find_tree(popup)
    assert listing.set(listing.get_children()[0],"distance") == "分页未完成"
    popup.destroy()
    ui.refresh()
    ui.switch("概览")
    track = find_tree(ui.body)
    assert track.set(track.get_children()[0],"count") == "首金 1"
    ui.star_details()
    root.update()
    root.grab_current().destroy()
    ui.pool.set("未收录类别 7  /  未收录卡池 7001")
    ui.draw()
    assert len(ui.rows)==10
    doc["gacha"]=[dict(doc["gacha"][0],pool_id=8001)]
    ui.imported(app.core.import_bytes(app.DB,json.dumps(doc).encode()))
    ui.pool.set("新手观测")
    ui.draw()
    assert ui.rows[0]["reason"]
    app.core.import_rows(app.DB,[dict(uid="pages",pool="翻页",category="弦定观测",
        id=str(i),time="2026-01-01 00:00:00",name="分页测试",rarity=4) for i in range(1,102)])
    ui.refresh()
    ui.uid.set("pages")
    ui.pools(None)
    ui.switch("观测明细")
    tree, search, identity = detail_controls()
    search.insert(0,"分页测试")
    assert len(tree.get_children())==100
    next(w for w in search.master.winfo_children()
         if isinstance(w,app.tk.Button) and w["text"]=="下一页").invoke()
    ui.refresh()
    tree, search, identity = detail_controls()
    assert len(tree.get_children())==1
    tree.selection_set(tree.get_children()[0])
    root.update()
    assert identity.get()=="1"
    ui.uid.set("demo")
    ui.pools(None)
    tree, search, identity = detail_controls()
    assert not identity.get() and not search.get() and len(tree.get_children())==8
    root.destroy()
print("GUI smoke passed")
