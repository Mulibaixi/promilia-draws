import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
import core
import starview
from test_starview import sample


class NoteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "db"
        self.doc = sample()
        self.uid = self.doc["account"]["uid"]
        self.doc["gacha"][0].update(item_id="999999", item_type="1")
        self.ingest()

    def ingest(self):
        return core.import_bytes(self.db, json.dumps(self.doc).encode())

    def test_correct_and_revoke_without_changing_rewards(self):
        original = core.records(self.db)
        self.assertEqual({r["reason"] for r in original}, {"奖励待核"})
        self.doc["account"]["uid"] = "123"
        self.ingest()
        core.set_note(self.db,self.uid,"角色","999999","新角色",5)
        self.assertEqual(self.ingest(), (0,10))
        rows = core.records(self.db)
        mine = [r for r in rows if r["raw"]["uid"] == self.uid]
        self.assertEqual(sum(r["rarity"] == 5 for r in mine), 2)
        self.assertEqual(sum(r["reason"] == "奖励待核" for r in rows), 10)
        self.assertEqual(starview.document(original), starview.document(mine))
        self.assertEqual(core.records(core.backup_database(self.db,self.db.parent)), rows)
        path = self.db.with_suffix(".csv")
        core.export_file(mine, path)
        with path.open(encoding="utf-8-sig", newline="") as src:
            labels = [r["local"] for r in csv.DictReader(src) if r["item_id"] == "999999"]
        self.assertEqual(labels, ["角色"])
        core.set_note(self.db,self.uid,"角色","999999",None)
        self.assertEqual([r for r in core.records(self.db) if r["raw"]["uid"] == self.uid], original)

    def test_confirmed_source_conflicts_and_catalog_precedence(self):
        self.doc["gacha"][0]["verified"] = False
        self.ingest()
        core.set_note(self.db,self.uid,"角色","999999","新角色",5)
        self.assertEqual({r["reason"] for r in core.records(self.db)}, {"来源未核"})
        with patch.dict(starview.ITEMS, {"999999": ["角色","后续内置名称",4]}):
            row = next(r for r in core.records(self.db) if r["raw"]["item_id"]=="999999")
            self.assertEqual((row["name"], row["rarity"], row["local"]), ("后续内置名称",4,""))

    def test_invalid_changes_preserve_previous_note(self):
        core.set_note(self.db,self.uid,"角色","999999","新角色",5)
        original = core.records(self.db)
        for args in [("角色","999999"," ",5),("角色","999999","新角色",True),
                     ("角色","999999",starview.ITEMS["101008"][1],5),
                     ("灵子","999999","新灵子",4),("角色","101008","旧名字",3),
                     ("角色","123123","不存在",3),("卡池","7002","不存在",None)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                core.set_note(self.db,self.uid,*args)
        self.assertEqual(core.records(self.db), original)

    def test_same_name_reruns_stay_separate_after_edit_and_undo(self):
        self.doc["gacha"] = [dict(r, pool_id=7002) for r in self.doc["gacha"]]
        self.ingest()
        core.set_note(self.db, self.uid, "卡池", "7002", "复刻")
        core.set_note(self.db, self.uid, "角色", "999999", "新角色", 5)
        root = app.tk.Tk()
        root.withdraw()
        with patch.object(app, "DB", self.db), patch.object(app.updater, "FROZEN", True):
            ui = app.App(root)
            self.addCleanup(ui.close)
            root.update_idletasks()
            ui.jump("未收录类别 7  /  未收录卡池 7001")
            for undo in (False, True):
                header = ui.body.winfo_children()[0]
                next(w for w in header.winfo_children() if w["text"].startswith("本地补录")).invoke()
                win = root.grab_current()
                fields = win.winfo_children()
                selector = next(w for w in fields if isinstance(w,app.ttk.Combobox))
                selector.current(next(i for i,s in enumerate(selector["values"]) if "卡池  #7001" in s))
                selector.event_generate("<<ComboboxSelected>>")
                root.update()
                if not undo:
                    next(w for w in fields if type(w) is app.ttk.Entry).insert(0,"复刻")
                with patch.object(app.messagebox, "askokcancel", return_value=True):
                    fields[-1].winfo_children()[0 if undo else 1].invoke()
                self.assertEqual(len(ui.rows), 10)
                self.assertEqual({r["raw"]["pool_id"] for r in ui.rows}, {7001})
                self.assertEqual(ui.rows[0]["pool"], "未收录卡池 7001" if undo else "复刻 · #7001")
                out = self.db.with_suffix(".json")
                with patch.object(app.filedialog,"asksaveasfilename",return_value=str(out)):
                    ui.save()
                self.assertEqual({r["pool_id"] for r in json.loads(out.read_text())["gacha"]}, {7001})
