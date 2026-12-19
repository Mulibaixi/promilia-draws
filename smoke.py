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
    for ext in ("csv","json"):
        target = Path(folder)/("out."+ext)
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(target)):
            ui.save()
        assert target.stat().st_size
    assert app.core.import_file(app.DB,target)==(0,6)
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
    root.destroy()
print("GUI smoke passed")
