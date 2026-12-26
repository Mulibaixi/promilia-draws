"""Offline draw archive and interchange format."""

from contextlib import closing, contextmanager
import csv
from datetime import datetime, timedelta, timezone
import re
import json
import os
from pathlib import Path
import sqlite3
import starstore
import starview
from tempfile import NamedTemporaryFile


CATEGORIES = ("弦定观测", "羁点观测", "新手观测", "角色常驻", "灵子常驻")
KINDS = ("角色", "灵子")
_REQUIRED = ("uid", "pool", "id", "name", "time", "rarity")
FIELDS = _REQUIRED + ('category', 'kind')
MAX_BYTES = 20 * 1024 * 1024


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("JSON 对象中有重复字段")
    return obj


def _validate(row, number):
    prefix = f"第 {number} 条记录"
    if not isinstance(row, dict) or not set(_REQUIRED) <= row.keys() <= set(FIELDS):
        raise ValueError(f"{prefix}须包含 {', '.join(_REQUIRED)}，仅可额外提供 category 和 kind")
    for field, choices in (("category", CATEGORIES), ("kind", KINDS)):
        value = row.setdefault(field, "")
        if value != "" and value not in choices:
            raise ValueError(f"{prefix}的 {field} 须为 {'、'.join(choices)} 或空字符串")
    for field in _REQUIRED[:-1]:
        value = row[field]
        if field in ("uid", "id") and type(value) is int and value >= 0:
            value = str(value)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 128 or not value.isprintable():
            raise ValueError(f"{prefix}的 {field} 应为 1 至 128 个可打印字符")
        row[field] = value.strip()
    if row["uid"].startswith(starview.PREFIX):
        raise ValueError("星图账号前缀仅用于 data.json，请使用其他账号代号")
    if type(row["rarity"]) is not int or not 1 <= row["rarity"] <= 5:
        raise ValueError(f"{prefix}的 rarity 应为 1 至 5 的整数")
    try:
        timestamp = datetime.strptime(row["time"], "%Y-%m-%d %H:%M:%S")
        if timestamp.isoformat(" ") != row["time"]:
            raise ValueError
    except ValueError:
        raise ValueError(f"{prefix}的 time 应为有效日期时间 YYYY-MM-DD HH:MM:SS") from None


def backup_database(db_path, folder):
    prefix = datetime.now().strftime("history-%Y%m%d-%H%M%S-")
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)) as source:
        with NamedTemporaryFile(dir=folder, prefix=prefix, suffix=".sqlite3", delete=False) as file:
            target = Path(file.name)
        try:
            with closing(sqlite3.connect(target)) as destination:
                source.backup(destination)
        except Exception:
            target.unlink(missing_ok=True)
            raise
    return target


def _open(db_path):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            starview.init(db)
            columns = tuple(col[1] for col in db.execute("PRAGMA table_info(draws)"))
            if columns == _REQUIRED:
                db.execute("ALTER TABLE draws RENAME TO legacy_draws")
            elif columns and columns != FIELDS:
                raise sqlite3.DatabaseError("记录库版本不兼容，未改动数据")
            db.execute("""CREATE TABLE IF NOT EXISTS draws (
                uid TEXT, pool TEXT, id TEXT, name TEXT, time TEXT, rarity INTEGER,
                category TEXT NOT NULL, kind TEXT NOT NULL,
                PRIMARY KEY(uid, category, pool, id))""")
            if columns == _REQUIRED:
                db.execute("INSERT INTO draws SELECT uid,pool,id,name,time,rarity,'','' FROM legacy_draws")
                db.execute("DROP TABLE legacy_draws")
    except sqlite3.Error:
        db.close()
        raise
    return db


def _schema2(row, number):
    """Normalize the public azur-promilia-toolkit schema, dropping raw payloads."""
    prefix = f"第 {number} 条 schema 2 记录"
    if not isinstance(row, dict) or type(row.get("schema")) is not int or row["schema"] != 2:
        raise ValueError(f"{prefix}版本错误或混合了不同格式")

    def identifier(key):
        value = row.get(key)
        if type(value) is int and value >= 0:
            value = str(value)
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value):
            raise ValueError(f"{prefix}的 {key} 缺失或格式错误")
        return value

    pool = row.get("pool_type")
    if pool not in ("limited", "standard", "beginner", "equip"):
        raise ValueError(f"{prefix}的 pool_type 未知")
    index = row.get("index_in_batch")
    if type(index) is not int or not 0 <= index <= 999:
        raise ValueError(f"{prefix}的 index_in_batch 应为 0 至 999 的整数")
    stamp = row.get("drawn_at")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-5][0-9])", stamp):
            raise ValueError
        local = datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=8)))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{prefix}的 drawn_at 须为带时区的 ISO 日期时间") from None
    return dict(uid=f"{identifier('region')}:{identifier('uid')}",
                pool=f"{pool}:{identifier('banner_id')}",
                id=f"{identifier('batch_id')}:{index:03d}",
                name=f"物品 #{identifier('item_id')}", rarity=row.get("rarity"),
                time=local.isoformat(" ", timespec="seconds")[:19])


def import_file(db_path, path):
    with open(path, "rb") as source:
        raw = source.read(MAX_BYTES + 1)
    return import_bytes(db_path, raw)


def _invalid_number(value):
    raise ValueError("JSON 含非标准数值")


def import_bytes(db_path, raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("文件超过 20 MiB，请将记录分批导入")
    try:
        rows = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys, parse_constant=_invalid_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("无法解析文件，请检查 UTF-8 编码和 JSON 格式") from exc
    if isinstance(rows, dict) and ("format" in rows or "gacha" in rows):
        with closing(_open(db_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = starstore.ingest(db,rows)
            if db.execute("SELECT 1 FROM draws WHERE uid=? LIMIT 1",
                          (starview.PREFIX+str(rows["account"]["uid"]),)).fetchone():
                raise ValueError("旧数据库有同名手动账号，请先备份并区分账号")
            return result
    if isinstance(rows, dict) and "schema" in rows:
        rows = [rows]
    if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "schema" in rows[0]:
        rows = [_schema2(row, i) for i, row in enumerate(rows, 1)]
    return import_rows(db_path, rows)


def import_rows(db_path, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("请提供非空 JSON 数组")
    for number, row in enumerate(rows, 1):
        _validate(row, number)

    added = 0
    with closing(_open(db_path)) as db, db:
        for number, row in enumerate(rows, 1):
            result = db.execute("""INSERT INTO draws(uid,pool,id,name,time,rarity,category,kind)
                VALUES (:uid,:pool,:id,:name,:time,:rarity,:category,:kind)
                ON CONFLICT(uid,category,pool,id) DO NOTHING""", row)
            if result.rowcount:
                added += 1
            else:
                existing = db.execute("""SELECT name,time,rarity,kind FROM draws
                    WHERE uid=:uid AND category=:category AND pool=:pool AND id=:id""", row).fetchone()
                if existing != (row["name"], row["time"], row["rarity"], row["kind"]):
                    raise ValueError(f"第 {number} 条记录的账号、卡池和 ID 相同但内容冲突，本批未导入")
    return added, len(rows) - added


def _order(row):
    identity = row["id"]
    numeric = identity.isascii() and identity.isdecimal()
    return (row["time"], row["uid"], row["category"], row["pool"], not numeric,
            int(identity) if numeric else 0, identity)


def snapshot(db_path):
    """Read draws and their pagination status in one SQLite transaction."""
    with closing(_open(db_path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        regular = sorted((dict(row) for row in db.execute("SELECT * FROM draws")), key=_order)
        return regular + starview.project(db), starview.pagination(db)


def records(db_path):
    return snapshot(db_path)[0]


def coverage(db_path):
    with closing(_open(db_path)) as db:
        return starview.pagination(db)


def set_label(db_path, uid, code, label):
    if label and label not in CATEGORIES:
        raise ValueError("未知分类")
    with closing(_open(db_path)) as db, db:
        db.execute("DELETE FROM star_labels WHERE uid=? AND code=?", (uid,code))
        if label:
            if db.execute("SELECT 1 FROM star_labels WHERE uid=? AND label=?", (uid,label)).fetchone():
                raise ValueError("该类别已关联其他编号，请先取消原关联")
            db.execute("INSERT INTO star_labels VALUES (?,?,?)",(uid,code,label))


def set_note(db_path, uid, kind, code, name, rarity=None):
    """Set or remove a local catalog entry, leaving the imported rewards unchanged."""
    with closing(_open(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if kind == "卡池":
            found = db.execute("SELECT 1 FROM star_draws WHERE uid=? AND pool_id=? LIMIT 1",
                               (uid, code)).fetchone()
            if not found or str(int(code)) != code or int(code) in starview.BANNERS or int(code) <= 0:
                raise ValueError("请选择当前星图账号未收录的卡池")
            rarity = None
        else:
            item_type = next((k for k,v in starview.KINDS.items() if v == kind), None)
            found = db.execute("SELECT 1 FROM star_draws WHERE uid=? AND item_type=? AND item_id=? LIMIT 1",
                               (uid, item_type, code)).fetchone()
            if not found or code in starview.ITEMS or not code.strip("0"):
                raise ValueError("请选择当前星图账号未收录的角色或灵子")
            if name is not None and (type(rarity) is not int or not 1 <= rarity <= 5):
                raise ValueError("请核对并选择星级")
        db.execute("DELETE FROM star_notes WHERE uid=? AND kind=? AND code=?", (uid,kind,code))
        if name is None:
            return
        name = name.strip()
        if not 1 <= len(name) <= 32 or not name.isprintable():
            raise ValueError("名称应为 1 至 32 个可打印字符")
        if kind != "卡池" and (any((kind,name) == (k,n) for k,n,_ in starview.ITEMS.values())
                or db.execute("SELECT 1 FROM star_notes WHERE uid=? AND kind=? AND name=?",
                              (uid,kind,name)).fetchone()):
            raise ValueError("图鉴已有同类型同名奖励，请核对名称和编号")
        db.execute("INSERT INTO star_notes VALUES (?,?,?,?,?)", (uid,kind,code,name,rarity))


def _csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


@contextmanager
def export_target(path):
    target = Path(path)
    suffix = target.suffix.lower()
    if suffix not in (".csv", ".json"):
        raise ValueError("导出文件名须以 .csv 或 .json 结尾")
    encoding = "utf-8-sig" if suffix == ".csv" else "utf-8"
    temp = NamedTemporaryFile("w", dir=target.parent, encoding=encoding, newline="", delete=False)
    try:
        with temp:
            yield temp
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def export_file(rows, path):
    star = bool(rows and "raw" in rows[0])
    if any(("raw" in r) != star for r in rows):
        raise ValueError("不能混合导出星图和手动数据")
    if star:
        document = starview.document(rows)
    with export_target(path) as temp:
        if Path(path).suffix.lower() == ".json":
            json.dump(document if star else rows, temp, ensure_ascii=False, indent=2)
        else:
            writer = csv.writer(temp)
            fields = FIELDS + (("reason","local") if star else ())
            raw_fields = ("pool_id","record_id","reward_index","item_type","item_id","gacha_time_raw","category","verified") if star else ()
            writer.writerow(fields + tuple("category_raw" if key == "category" else key for key in raw_fields))
            for row in rows:
                writer.writerow([_csv_cell(row.get(key,"")) for key in fields] +
                                [_csv_cell(row["raw"].get(key,"")) for key in raw_fields])
