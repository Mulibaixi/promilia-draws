import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app


class ScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.enterContext(patch.object(app, "DB", self.path / "db"))
        root = app.tk.Tk()
        root.withdraw()
        row = dict(uid="demo", pool="活动", category="弦定观测", id="1", kind="角色",
                   name="旧记录", time="2026-01-01 10:00:00", rarity=5)
        app.core.import_rows(app.DB, [row, dict(row, category="", name="未分类记录")])
        with patch.object(app.updater, "FROZEN", True):
            self.ui = app.App(root)
        self.addCleanup(self.ui.close)
        root.update_idletasks()

    def test_only_poll_while_watching(self):
        ui = self.ui
        source = self.path / "watch.json"
        source.write_text("[]")
        def timers():
            return ui.root.tk.call("after","info")
        with patch.object(app.filedialog, "askopenfilename", return_value=str(source)), \
             patch.object(app.messagebox, "askokcancel", return_value=True):
            ui.watch()
            timer = ui.watch_timer
            self.assertIn(timer, timers())
            ui.watch()
            self.assertNotIn(timer, timers())
            self.assertIn(ui.watch_timer, timers())
        ui.stop(refresh=False)
        self.assertNotIn(ui.watch_timer, timers())

    def test_new_uid_equal_to_previous_display_label(self):
        ui = self.ui
        ui.manual()
        form = ui.root.grab_current().winfo_children()
        uid, category, pool = [w for w in form if isinstance(w, app.ttk.Combobox)]
        uid.set("1  demo")
        category.set("弦定观测")
        pool.set("活动")
        next(w for w in form if isinstance(w, app.tk.Text)).insert(
            "1.0", "2 2026-01-02 10:00:00 5 角色 新记录\n3 2026-02-01 10:00:00 3 灵子 另一条")
        with patch.object(app.messagebox, "askokcancel", return_value=True):
            form[-1].winfo_children()[0].invoke()
        self.assertEqual(ui.uid.get(), "1  demo")
        ui.switch("观测明细")
        tools = next(w.master for frame in ui.body.winfo_children() for w in frame.winfo_children()
                     if isinstance(w, app.tk.Checkbutton))
        next(w for w in tools.winfo_children() if isinstance(w, app.ttk.Entry)).insert(0, "2026-01")
        next(w for w in tools.winfo_children() if isinstance(w, app.tk.Checkbutton)).invoke()
        tree = next(w for w in ui.body.winfo_children() if isinstance(w, app.ttk.Treeview))
        self.assertEqual(len(tree.get_children()), 1)
        target = self.path / "out.json"
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(target)):
            ui.save()
        rows = json.loads(target.read_text(encoding="utf8"))
        self.assertEqual([(r["uid"], r["id"]) for r in rows], [("1  demo", "2"), ("1  demo", "3")])

    def test_uncategorized_overview_title(self):
        self.ui.jump("未分类")
        self.assertEqual([r["name"] for r in self.ui.rows], ["未分类记录"])
        header = self.ui.body.winfo_children()[0]
        self.assertEqual(header.winfo_children()[0].cget("text"), "未分类")

    def test_calendar_scope_refresh_and_details(self):
        ui = self.ui
        app.core.import_rows(app.DB, [dict(ui.rows[0], id="2", time="2027-02-02 12:00:00")])
        ui.refresh()
        ui.switch("月度回顾")
        self.assertEqual(ui.month, "2027-02")

        def widgets(parent):
            for w in parent.winfo_children():
                yield w
                yield from widgets(w)

        timeline = next(w for w in widgets(ui.body) if isinstance(w, app.ttk.Treeview))
        timeline.selection_set("2026-01")
        ui.root.update()
        self.assertEqual(ui.month, "2026-01")
        ui.refresh()
        self.assertEqual(ui.month, "2026-01")
        next(w for w in widgets(ui.body) if isinstance(w, app.tk.Button)).invoke()
        self.assertEqual(ui.view, "观测明细")
        self.assertEqual(ui.detail_filters, ("日期 2026-01", False, 0))
        tree = next(w for w in widgets(ui.body) if isinstance(w, app.ttk.Treeview))
        self.assertEqual(len(tree.get_children()), 2)
        ui.switch("月度回顾")
        self.assertEqual(ui.month, "2026-01")
        ui.jump("未分类")
        self.assertEqual(ui.month, "2027-02")
